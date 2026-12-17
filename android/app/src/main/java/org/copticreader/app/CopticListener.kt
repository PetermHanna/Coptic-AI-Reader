package org.copticreader.app

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.annotation.SuppressLint
import android.app.ActivityManager
import android.content.Context
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.SystemClock
import org.json.JSONArray
import java.io.File
import java.io.FileInputStream
import java.io.RandomAccessFile
import java.nio.FloatBuffer
import java.nio.LongBuffer
import java.nio.MappedByteBuffer
import java.nio.channels.FileChannel
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledExecutorService
import java.util.concurrent.TimeUnit
import kotlin.math.sqrt

/**
 * Follows Coptic by sound, fully on the phone (no internet):
 * microphone -> last 4 s -> 80-band features (Fbank) -> ZIPA small phone recognizer
 * (Zhu et al. 2025, ~64M parameters, 71 MB, ONNX Runtime) -> list of IPA sounds ->
 * the page finds them in the book's Coptic text (src/sounds.js).
 *
 * Light by design: one 4 s step takes ~0.1 s on a laptop core pair (vs ~0.55 s for
 * the wav2vec2 model used before), the model is memory-mapped and used in place
 * (straight from the app package on 64-bit phones), 2 threads, and the loop always
 * rests at least as long as a step took.
 */
class CopticListener(
    private val context: Context,
    private val onSounds: (String) -> Unit,
    private val onStatus: (String) -> Unit,
    private val onFailed: (String) -> Unit,
) {
    private val worker: ScheduledExecutorService = Executors.newSingleThreadScheduledExecutor()
    private var record: AudioRecord? = null
    @Volatile private var running = false
    private var session: OrtSession? = null
    private var modelBuffer: MappedByteBuffer? = null // keep mapped while the session lives
    private val fbank = Fbank()

    // ring buffer with the last WINDOW_S seconds of audio
    private val ring = FloatArray(SAMPLE_RATE * WINDOW_S)
    private var written = 0L
    private val lock = Any()
    private var steps = 0

    fun start() {
        running = true
        worker.execute {
            try {
                val (s, vocab) = loadModel()
                if (!running) return@execute
                session = s
                Breadcrumbs.mark(context, "starting the microphone for Coptic")
                startMicrophone()
                Breadcrumbs.mark(context, "listening for Coptic")
                onStatus("Listening for Coptic…")
                worker.schedule({ loop(s, vocab) }, STEP_MS, TimeUnit.MILLISECONDS)
            } catch (e: Throwable) {
                running = false
                Breadcrumbs.clear(context)
                onFailed("Coptic AI could not start: ${e.message ?: e.javaClass.simpleName}")
            }
        }
    }

    fun stop() {
        running = false
        worker.shutdownNow()
        record?.let { runCatching { it.stop() }; it.release() }
        record = null
        Breadcrumbs.clear(context)
        // close the model only after a running step has finished (never mid-run)
        val s = session
        session = null
        Thread {
            runCatching { worker.awaitTermination(10, TimeUnit.SECONDS) }
            runCatching { s?.close() }
            modelBuffer = null
        }.start()
    }

    private fun loadModel(): Pair<OrtSession, Map<Int, String>> {
        val am = context.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        val mi = ActivityManager.MemoryInfo().also { am.getMemoryInfo(it) }
        if (mi.availMem < 150L * 1024 * 1024) {
            throw IllegalStateException("not enough free memory (${mi.availMem / 1_048_576} MB). Close other apps and try again.")
        }
        // older app versions kept a 320 MB model here: free that space
        for (old in listOf("w2v_int8.ort", "w2v_int8.onnx")) File(context.filesDir, old).delete()

        // tokens.txt: "<symbol> <id>" per line
        val vocab = context.assets.open("model/tokens.txt").bufferedReader().readLines()
            .mapNotNull { line -> line.trim().split(Regex("\\s+")).takeIf { it.size == 2 }?.let { it[1].toInt() to it[0] } }
            .toMap()

        val prefs = context.getSharedPreferences("coptic_ai", Context.MODE_PRIVATE)
        if (prefs.getBoolean(DIRECT_PENDING, false)) {
            // the app died while loading the model in place last time: use a copy from now on
            prefs.edit().putBoolean(DIRECT_FAILED, true).putBoolean(DIRECT_PENDING, false).commit()
        }
        if (android.os.Process.is64Bit() && !prefs.getBoolean(DIRECT_FAILED, false)) {
            try {
                prefs.edit().putBoolean(DIRECT_PENDING, true).commit()
                val session = openSession(modelInPackage())
                prefs.edit().putBoolean(DIRECT_PENDING, false).commit()
                File(context.filesDir, MODEL).delete()     // a copy from an older version
                return session to vocab
            } catch (e: Exception) {
                prefs.edit().putBoolean(DIRECT_FAILED, true).putBoolean(DIRECT_PENDING, false).commit()
                modelBuffer = null
            }
        }
        return openSession(modelCopy()) to vocab
    }

    /**
     * The model inside the app package, read in place: it is stored uncompressed
     * (build.gradle.kts), so no 71 MB copy on the phone. Only on 64-bit phones: the
     * model starts 4 bytes off an 8-byte boundary there, which 64-bit ARM reads fine
     * (checked: identical output) but some 32-bit instructions do not.
     */
    private fun modelInPackage(): MappedByteBuffer =
        context.assets.openFd("model/$MODEL").use { fd ->
            FileInputStream(fd.fileDescriptor).channel.use { ch ->
                ch.map(FileChannel.MapMode.READ_ONLY, fd.startOffset, fd.length)
            }
        }

    /** A copy of the model in the app's files (made once). */
    private fun modelCopy(): MappedByteBuffer {
        val file = File(context.filesDir, MODEL)
        val size = context.assets.openFd("model/$MODEL").use { it.length }
        if (!file.exists() || file.length() != size) {
            Breadcrumbs.mark(context, "preparing the Coptic AI (copying the model)")
            onStatus("Preparing the Coptic AI (first time only)…")
            context.assets.open("model/$MODEL").use { input -> file.outputStream().use { input.copyTo(it, 1 shl 20) } }
        }
        return RandomAccessFile(file, "r").use { raf -> raf.channel.map(FileChannel.MapMode.READ_ONLY, 0, raf.length()) }
    }

    /** Open the model and run it once on silence, so a problem shows here, not mid-service. */
    private fun openSession(buffer: MappedByteBuffer): OrtSession {
        Breadcrumbs.mark(context, "loading the Coptic AI model")
        modelBuffer = buffer
        val opts = OrtSession.SessionOptions().apply {
            setIntraOpNumThreads(2)               // gentle on battery and heat
            setCPUArenaAllocator(false)
            setMemoryPatternOptimization(false)
            addConfigEntry("session.use_ort_model_bytes_directly", "1")
            addConfigEntry("session.use_ort_model_bytes_for_initializers", "1")
            addConfigEntry("session.disable_prepacking", "1")
        }
        val session = OrtEnvironment.getEnvironment().createSession(buffer, opts)
        try {
            val env = OrtEnvironment.getEnvironment()
            val frames = 100L
            OnnxTensor.createTensor(env, FloatBuffer.wrap(FloatArray(frames.toInt() * 80) { -15f }), longArrayOf(1, frames, 80)).use { x ->
                OnnxTensor.createTensor(env, LongBuffer.wrap(longArrayOf(frames)), longArrayOf(1)).use { lens ->
                    session.run(mapOf("x" to x, "x_lens" to lens)).close()
                }
            }
        } catch (e: Exception) {
            session.close()
            throw e
        }
        return session
    }

    @SuppressLint("MissingPermission") // checked by MainActivity before starting
    private fun startMicrophone() {
        val min = AudioRecord.getMinBufferSize(SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val rec = AudioRecord(
            MediaRecorder.AudioSource.VOICE_RECOGNITION, SAMPLE_RATE,
            AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, maxOf(min, SAMPLE_RATE),
        )
        if (rec.state != AudioRecord.STATE_INITIALIZED) {
            rec.release()
            throw IllegalStateException("the microphone is not available (used by another app?)")
        }
        record = rec
        rec.startRecording()
        Thread {
            val buf = ShortArray(1600)
            while (running) {
                val n = try { rec.read(buf, 0, buf.size) } catch (e: Throwable) { -1 }
                if (n <= 0) { if (!running) break; SystemClock.sleep(20); continue }
                synchronized(lock) {
                    for (i in 0 until n) ring[((written + i) % ring.size).toInt()] = buf[i] / 32768f
                    written += n
                }
            }
        }.apply { isDaemon = true; name = "coptic-mic"; start() }
    }

    /** Run a step, then rest at least as long as it took (and at least STEP_MS). */
    private fun loop(session: OrtSession, vocab: Map<Int, String>) {
        if (!running) return
        val t0 = SystemClock.elapsedRealtime()
        step(session, vocab)
        val took = SystemClock.elapsedRealtime() - t0
        if (running) runCatching {
            worker.schedule({ loop(session, vocab) }, maxOf(STEP_MS, took), TimeUnit.MILLISECONDS)
        }
    }

    /** Recognize the sounds of the last 4 seconds and send them to the page. */
    private fun step(session: OrtSession, vocab: Map<Int, String>) {
        try {
            val audio: FloatArray
            synchronized(lock) {
                val n = minOf(written, ring.size.toLong()).toInt()
                if (n < SAMPLE_RATE) return
                audio = FloatArray(n) { i -> ring[((written - n + i) % ring.size).toInt()] }
            }
            var mean = 0.0
            for (v in audio) mean += v
            mean /= audio.size
            var sq = 0.0
            for (v in audio) sq += (v - mean) * (v - mean)
            if (sqrt(sq / audio.size) < 0.003) { onSounds("[]"); return } // silence

            val t0 = SystemClock.elapsedRealtime()
            val feats = fbank.compute(audio)
            val flat = FloatArray(feats.size * 80)
            for (f in feats.indices) System.arraycopy(feats[f], 0, flat, f * 80, 80)
            val env = OrtEnvironment.getEnvironment()
            OnnxTensor.createTensor(env, FloatBuffer.wrap(flat), longArrayOf(1, feats.size.toLong(), 80)).use { x ->
                OnnxTensor.createTensor(env, LongBuffer.wrap(longArrayOf(feats.size.toLong())), longArrayOf(1)).use { lens ->
                    session.run(mapOf("x" to x, "x_lens" to lens)).use { out ->
                        @Suppress("UNCHECKED_CAST")
                        val logProbs = (out[0].value as Array<Array<FloatArray>>)[0]
                        onSounds(decode(logProbs, vocab).toString())
                    }
                }
            }
            if (++steps == 2) onStatus("Coptic AI running (${SystemClock.elapsedRealtime() - t0} ms per step)")
        } catch (e: Throwable) {
            running = false
            onFailed("Coptic AI stopped: ${e.message ?: e.javaClass.simpleName}")
        }
    }

    companion object {
        const val SAMPLE_RATE = 16000
        const val WINDOW_S = 4
        const val STEP_MS = 1000L
        const val MODEL = "zipa_small_ns.ort"
        private const val DIRECT_PENDING = "direct_load_pending"
        private const val DIRECT_FAILED = "direct_load_failed"
        /** Make "no sound" less likely, so quiet chanted syllables are still reported (tuned on real Coptic). */
        const val BLANK_PENALTY = 3f
        private val SKIP = setOf("<blk>", "<sos/eos>", "<unk>", "▁")

        /** Greedy CTC: best symbol per frame (blank penalised), merge repeats, drop blanks. */
        fun decode(logProbs: Array<FloatArray>, vocab: Map<Int, String>): JSONArray {
            val phones = JSONArray()
            var last = -1
            for (frame in logProbs) {
                var best = 0
                var bestScore = frame[0] - BLANK_PENALTY
                for (k in 1 until frame.size) if (frame[k] > bestScore) { best = k; bestScore = frame[k] }
                if (best != last && best != 0) {
                    val p = vocab[best]
                    if (p != null && p !in SKIP) phones.put(p)
                }
                last = best
            }
            return phones
        }
    }
}
