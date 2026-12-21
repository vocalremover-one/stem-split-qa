// Package stemsplitqa provides zero-dependency PCM WAV audio quality auditing
// for 4-stem separation workflows: peak dBFS, RMS dBFS, crest factor, digital
// clipping percentage, stereo L/R correlation, mid/side energy balance, and
// separation readiness scoring.
package stemsplitqa

import (
	"encoding/binary"
	"errors"
	"fmt"
	"math"
	"os"
	"path/filepath"
)

// TrackReport holds loudness, clipping, stereo geometry, and readiness warnings for a WAV file.
type TrackReport struct {
	File              string   `json:"file"`
	SampleRate        uint32   `json:"sample_rate"`
	Channels          uint16   `json:"channels"`
	BitsPerSample     uint16   `json:"bits_per_sample"`
	DurationSec       float64  `json:"duration_sec"`
	PeakDBFS          float64  `json:"peak_dbfs"`
	RMSDBFS           float64  `json:"rms_dbfs"`
	CrestFactorDB     float64  `json:"crest_factor_db"`
	ClippedPct        float64  `json:"clipped_pct"`
	StereoCorrelation float64  `json:"stereo_correlation"`
	MidEnergyPct      float64  `json:"mid_energy_pct"`
	SideEnergyPct     float64  `json:"side_energy_pct"`
	ReadinessScore    int      `json:"readiness_score"`
	Passed            bool     `json:"passed"`
	Warnings          []string `json:"warnings"`
}

func roundTo(v float64, places int) float64 {
	p := math.Pow(10, float64(places))
	return math.Round(v*p) / p
}

func toDBFS(linear float64) float64 {
	if linear <= 1e-12 {
		return -120.0
	}
	return roundTo(20.0*math.Log10(linear), 2)
}

// InspectWAV parses an uncompressed 16-bit or 24-bit PCM RIFF WAVE file and
// returns its loudness, clipping, stereo geometry, and readiness score.
func InspectWAV(path string) (TrackReport, error) {
	raw, err := os.ReadFile(path)
	if err != nil {
		return TrackReport{}, err
	}
	return InspectWAVBytes(filepath.Base(path), raw)
}

// InspectWAVBytes inspects a PCM WAV payload from memory.
func InspectWAVBytes(name string, raw []byte) (TrackReport, error) {
	if len(raw) < 44 || string(raw[0:4]) != "RIFF" || string(raw[8:12]) != "WAVE" {
		return TrackReport{}, errors.New("not a valid RIFF WAVE file")
	}

	var audioFormat, channels, bitsPerSample uint16
	var sampleRate uint32
	var dataChunk []byte

	pos := 12
	for pos+8 <= len(raw) {
		chunkID := string(raw[pos : pos+4])
		chunkSize := int(binary.LittleEndian.Uint32(raw[pos+4 : pos+8]))
		start := pos + 8
		end := start + chunkSize
		if end > len(raw) {
			end = len(raw)
		}
		if chunkID == "fmt " && end-start >= 16 {
			audioFormat = binary.LittleEndian.Uint16(raw[start : start+2])
			channels = binary.LittleEndian.Uint16(raw[start+2 : start+4])
			sampleRate = binary.LittleEndian.Uint32(raw[start+4 : start+8])
			bitsPerSample = binary.LittleEndian.Uint16(raw[start+14 : start+16])
		} else if chunkID == "data" {
			dataChunk = raw[start:end]
		}
		pos = end
		if chunkSize%2 == 1 {
			pos++
		}
	}

	if audioFormat != 1 {
		return TrackReport{}, fmt.Errorf("unsupported WAV format %d (only uncompressed PCM=1 supported)", audioFormat)
	}
	if channels < 1 || channels > 2 {
		return TrackReport{}, fmt.Errorf("unsupported channel count %d (expected 1 or 2)", channels)
	}
	if bitsPerSample != 16 && bitsPerSample != 24 {
		return TrackReport{}, fmt.Errorf("unsupported bit depth %d (expected 16 or 24)", bitsPerSample)
	}
	if len(dataChunk) == 0 || sampleRate == 0 {
		return TrackReport{}, errors.New("WAV file missing audio data or sample rate")
	}

	bytesPerSample := int(bitsPerSample / 8)
	frameBytes := bytesPerSample * int(channels)
	numFrames := len(dataChunk) / frameBytes
	if numFrames == 0 {
		return TrackReport{}, errors.New("WAV file contains zero audio frames")
	}

	var peak, sumSq float64
	var clipped int
	var sumL2, sumR2, sumLR, sumMid2, sumSide2 float64

	readSample := func(offset int) float64 {
		if bitsPerSample == 16 {
			s := int16(binary.LittleEndian.Uint16(dataChunk[offset : offset+2]))
			return float64(s) / 32768.0
		}
		b0 := int32(dataChunk[offset])
		b1 := int32(dataChunk[offset+1])
		b2 := int32(int8(dataChunk[offset+2]))
		v := (b2 << 16) | (b1 << 8) | b0
		return float64(v) / 8388608.0
	}

	totalSamples := numFrames * int(channels)
	for f := 0; f < numFrames; f++ {
		base := f * frameBytes
		l := readSample(base)
		r := l
		if channels == 2 {
			r = readSample(base + bytesPerSample)
		}

		for ch := 0; ch < int(channels); ch++ {
			s := l
			if ch == 1 {
				s = r
			}
			absS := math.Abs(s)
			if absS > peak {
				peak = absS
			}
			if absS >= 0.999 {
				clipped++
			}
			sumSq += s * s
		}

		sumL2 += l * l
		sumR2 += r * r
		sumLR += l * r
		mid := 0.5 * (l + r)
		side := 0.5 * (l - r)
		sumMid2 += mid * mid
		sumSide2 += side * side
	}

	rms := math.Sqrt(sumSq / float64(totalSamples))
	peakDB := toDBFS(peak)
	rmsDB := toDBFS(rms)
	crestDB := roundTo(peakDB-rmsDB, 2)
	clippedPct := roundTo(float64(clipped)/float64(totalSamples)*100.0, 3)

	corr := 1.0
	if channels == 2 && sumL2 > 1e-12 && sumR2 > 1e-12 {
		corr = roundTo(sumLR/math.Sqrt(sumL2*sumR2), 3)
	}
	totalMS := sumMid2 + sumSide2
	midPct, sidePct := 100.0, 0.0
	if totalMS > 1e-12 {
		midPct = roundTo(sumMid2/totalMS*100.0, 1)
		sidePct = roundTo(sumSide2/totalMS*100.0, 1)
	}

	score := 100
	warnings := make([]string, 0)
	if clippedPct > 0.05 {
		score -= 25
		warnings = append(warnings, fmt.Sprintf("Digital clipping detected (%.3f%% of samples >= -0.01 dBFS).", clippedPct))
	} else if peakDB > -0.3 {
		score -= 10
		warnings = append(warnings, fmt.Sprintf("Low peak headroom (%.2f dBFS > -0.30 dBFS).", peakDB))
	}
	if rmsDB < -30.0 {
		score -= 15
		warnings = append(warnings, fmt.Sprintf("Very quiet source (RMS %.2f dBFS < -30 dBFS).", rmsDB))
	}
	if crestDB < 6.0 && rmsDB > -30.0 {
		score -= 15
		warnings = append(warnings, fmt.Sprintf("Heavy dynamic compression (crest factor %.2f dB < 6.0 dB).", crestDB))
	}
	if channels == 2 && corr < 0.0 {
		score -= 20
		warnings = append(warnings, fmt.Sprintf("Negative stereo L/R correlation (%.3f); phase cancellation risk.", corr))
	}
	if score < 0 {
		score = 0
	}

	return TrackReport{
		File:              name,
		SampleRate:        sampleRate,
		Channels:          channels,
		BitsPerSample:     bitsPerSample,
		DurationSec:       roundTo(float64(numFrames)/float64(sampleRate), 2),
		PeakDBFS:          peakDB,
		RMSDBFS:           rmsDB,
		CrestFactorDB:     crestDB,
		ClippedPct:        clippedPct,
		StereoCorrelation: corr,
		MidEnergyPct:      midPct,
		SideEnergyPct:     sidePct,
		ReadinessScore:    score,
		Passed:            len(warnings) == 0,
		Warnings:          warnings,
	}, nil
}
