package org.copticreader.app

import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin

/**
 * 80-band log-mel filterbank features, computed exactly like lhotse's Kaldi
 * `Fbank(FbankConfig(num_filters=80, dither=0.0, snip_edges=False))`, which is what
 * the ZIPA model was trained with: 16 kHz audio in [-1, 1], 25 ms Povey window every
 * 10 ms, DC offset removed, pre-emphasis 0.97, 512-point power spectrum, 80 mel bands
 * (torchaudio-compatible) from 20 Hz to 7600 Hz, natural log floored at float epsilon.
 * Checked against lhotse by FbankTest (unit test).
 */
class Fbank {
    private val win = 400          // 25 ms
    private val shift = 160        // 10 ms
    private val nfft = 512
    private val bins = 80
    private val window = FloatArray(win) { i ->
        // Povey window: Hann (symmetric) to the power 0.85
        (0.5 - 0.5 * cos(2.0 * PI * i / (win - 1))).pow(0.85).toFloat()
    }
    private val melBank: Array<FloatArray> = melBanks()
    private val cosT = DoubleArray(nfft / 2) { cos(-2.0 * PI * it / nfft) }
    private val sinT = DoubleArray(nfft / 2) { sin(-2.0 * PI * it / nfft) }
    private val eps = Math.ulp(1.0f)   // torch.finfo(float32).eps

    /** Returns features [frames][80]. */
    fun compute(audio: FloatArray): Array<FloatArray> {
        val n = audio.size
        val frames = (n + shift / 2) / shift
        if (frames <= 0) return emptyArray()
        // snip_edges = False: reflect the signal at both ends
        val padLeft = (win - shift) / 2
        val total = (frames - 1) * shift + win
        val padRight = total - n - padLeft
        val x = FloatArray(total)
        for (i in 0 until padLeft) x[i] = audio[padLeft - 1 - i]
        System.arraycopy(audio, 0, x, padLeft, n)
        for (i in 0 until max(padRight, 0)) x[padLeft + n + i] = audio[n - 1 - i]

        val out = Array(frames) { FloatArray(bins) }
        val re = DoubleArray(nfft)
        val im = DoubleArray(nfft)
        val frame = DoubleArray(win)
        for (f in 0 until frames) {
            val start = f * shift
            var mean = 0.0
            for (i in 0 until win) { frame[i] = x[start + i].toDouble(); mean += frame[i] }
            mean /= win
            for (i in 0 until win) frame[i] -= mean
            // pre-emphasis; the first sample uses itself as its predecessor ("replicate")
            for (i in win - 1 downTo 1) frame[i] -= 0.97 * frame[i - 1]
            frame[0] -= 0.97 * frame[0]
            for (i in 0 until nfft) { re[i] = if (i < win) frame[i] * window[i] else 0.0; im[i] = 0.0 }
            fft(re, im)
            val row = out[f]
            for (b in 0 until bins) {
                val w = melBank[b]
                var s = 0.0
                for (k in 0..nfft / 2) if (w[k] != 0f) s += w[k] * (re[k] * re[k] + im[k] * im[k])
                row[b] = ln(max(s.toFloat(), eps))
            }
        }
        return out
    }

    /** In-place iterative radix-2 FFT. */
    private fun fft(re: DoubleArray, im: DoubleArray) {
        val n = re.size
        var j = 0
        for (i in 1 until n) {
            var bit = n shr 1
            while (j and bit != 0) { j = j xor bit; bit = bit shr 1 }
            j = j xor bit
            if (i < j) {
                var t = re[i]; re[i] = re[j]; re[j] = t
                t = im[i]; im[i] = im[j]; im[j] = t
            }
        }
        var len = 2
        while (len <= n) {
            val step = n / len
            for (i in 0 until n step len) {
                for (k in 0 until len / 2) {
                    val c = cosT[k * step]; val s = sinT[k * step]
                    val a = i + k; val b = a + len / 2
                    val tr = re[b] * c - im[b] * s
                    val ti = re[b] * s + im[b] * c
                    re[b] = re[a] - tr; im[b] = im[a] - ti
                    re[a] += tr; im[a] += ti
                }
            }
            len = len shl 1
        }
    }

    private fun melBanks(): Array<FloatArray> {
        fun mel(f: Double) = 1127.0 * ln(1.0 + f / 700.0)
        val sampleRate = 16000.0
        val low = mel(20.0)
        val high = mel(sampleRate / 2 - 400.0)
        val delta = (high - low) / (bins + 1)
        val binWidth = sampleRate / nfft
        return Array(bins) { b ->
            val left = low + b * delta
            val center = low + (b + 1) * delta
            val right = low + (b + 2) * delta
            FloatArray(nfft / 2 + 1) { k ->
                if (k == nfft / 2) 0f else {   // the Nyquist bin has weight 0 (torchaudio layout)
                    val m = mel(binWidth * k)
                    max(0.0, min((m - left) / (center - left), (right - m) / (right - center))).toFloat()
                }
            }
        }
    }
}
