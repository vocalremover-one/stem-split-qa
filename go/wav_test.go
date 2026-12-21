package stemsplitqa

import (
	"bytes"
	"encoding/binary"
	"math"
	"testing"
)

func buildTestWAV16(sampleRate uint32, channels uint16, numFrames int, gen func(i int) (float64, float64)) []byte {
	dataSize := uint32(numFrames * int(channels) * 2)
	buf := new(bytes.Buffer)
	buf.WriteString("RIFF")
	_ = binary.Write(buf, binary.LittleEndian, uint32(36+dataSize))
	buf.WriteString("WAVE")
	buf.WriteString("fmt ")
	_ = binary.Write(buf, binary.LittleEndian, uint32(16))
	_ = binary.Write(buf, binary.LittleEndian, uint16(1)) // PCM
	_ = binary.Write(buf, binary.LittleEndian, channels)
	_ = binary.Write(buf, binary.LittleEndian, sampleRate)
	_ = binary.Write(buf, binary.LittleEndian, sampleRate*uint32(channels)*2)
	_ = binary.Write(buf, binary.LittleEndian, channels*2)
	_ = binary.Write(buf, binary.LittleEndian, uint16(16))
	buf.WriteString("data")
	_ = binary.Write(buf, binary.LittleEndian, dataSize)

	clamp := func(v float64) int16 {
		if v > 0.9999 {
			v = 0.9999
		} else if v < -1.0 {
			v = -1.0
		}
		return int16(math.Round(v * 32767.0))
	}
	for i := 0; i < numFrames; i++ {
		l, r := gen(i)
		_ = binary.Write(buf, binary.LittleEndian, clamp(l))
		if channels == 2 {
			_ = binary.Write(buf, binary.LittleEndian, clamp(r))
		}
	}
	return buf.Bytes()
}

func TestInspectWAVCleanAndClippedAndOutOfPhase(t *testing.T) {
	// 1. Clean stereo track with healthy headroom (-6 dBFS peak, dynamic envelope)
	clean := buildTestWAV16(44100, 2, 4410, func(i int) (float64, float64) {
		env := 0.25 + 0.25*math.Pow(math.Sin(float64(i)/400.0), 4)
		s := env * math.Sin(2*math.Pi*440*float64(i)/44100)
		return s, s * 0.9
	})
	repClean, err := InspectWAVBytes("clean.wav", clean)
	if err != nil {
		t.Fatalf("clean err: %v", err)
	}
	if repClean.ClippedPct != 0 || repClean.StereoCorrelation < 0.9 {
		t.Fatalf("unexpected clean report: %+v", repClean)
	}

	// 2. Hard clipped track
	clipped := buildTestWAV16(44100, 2, 4410, func(i int) (float64, float64) {
		s := 2.5 * math.Sin(2*math.Pi*440*float64(i)/44100)
		return s, s
	})
	repClip, err := InspectWAVBytes("clipped.wav", clipped)
	if err != nil {
		t.Fatalf("clipped err: %v", err)
	}
	if repClip.Passed || repClip.ClippedPct <= 0.05 {
		t.Fatalf("expected clipping warning, got %+v", repClip)
	}

	// 3. Inverted phase stereo track
	outOfPhase := buildTestWAV16(44100, 2, 4410, func(i int) (float64, float64) {
		s := 0.4 * math.Sin(2*math.Pi*440*float64(i)/44100)
		return s, -s
	})
	repPhase, err := InspectWAVBytes("phase.wav", outOfPhase)
	if err != nil {
		t.Fatalf("phase err: %v", err)
	}
	if repPhase.Passed || repPhase.StereoCorrelation >= 0 {
		t.Fatalf("expected negative stereo correlation warning, got %+v", repPhase)
	}
}
