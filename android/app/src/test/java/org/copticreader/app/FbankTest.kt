package org.copticreader.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * The app's features must match what the ZIPA model was trained with.
 * Reference: lhotse Fbank(num_filters=80, dither=0, snip_edges=False) on 4 s of a
 * real Coptic recording (the Creed), saved by research/step1 (see README).
 */
class FbankTest {
    private fun floats(name: String): FloatArray {
        val bytes = javaClass.classLoader!!.getResourceAsStream("fbank/$name")!!.readBytes()
        val buf = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer()
        return FloatArray(buf.remaining()).also { buf.get(it) }
    }

    @Test
    fun matchesLhotse() {
        val audio = floats("audio.f32")
        val expected = floats("expected.f32")
        val got = Fbank().compute(audio)
        assertEquals(expected.size / 80, got.size)
        var maxDiff = 0f
        var sumDiff = 0.0
        for (f in got.indices) for (b in 0 until 80) {
            val d = kotlin.math.abs(got[f][b] - expected[f * 80 + b])
            maxDiff = maxOf(maxDiff, d)
            sumDiff += d
        }
        println("fbank vs lhotse: max diff $maxDiff, mean diff ${sumDiff / (got.size * 80)}")
        assertTrue("max difference $maxDiff", maxDiff < 1e-2f)
    }
}
