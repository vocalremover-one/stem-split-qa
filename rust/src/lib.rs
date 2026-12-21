//! Zero-dependency PCM WAV audio quality auditor for 4-stem separation workflows.
//!
//! Computes Peak dBFS, RMS dBFS, Crest Factor, digital clipping percentage,
//! stereo L/R correlation, Mid/Side energy balance, and a 0–100 readiness score
//! using only the Rust standard library.

use std::fs;
use std::path::Path;

/// Loudness, clipping, stereo geometry, and readiness summary for a PCM WAV track.
#[derive(Debug, Clone)]
pub struct TrackReport {
    pub file: String,
    pub sample_rate: u32,
    pub channels: u16,
    pub bits_per_sample: u16,
    pub duration_sec: f64,
    pub peak_dbfs: f64,
    pub rms_dbfs: f64,
    pub crest_factor_db: f64,
    pub clipped_pct: f64,
    pub stereo_correlation: f64,
    pub mid_energy_pct: f64,
    pub side_energy_pct: f64,
    pub readiness_score: u8,
    pub passed: bool,
    pub warnings: Vec<String>,
}

fn round_to(val: f64, places: i32) -> f64 {
    let p = 10_f64.powi(places);
    (val * p).round() / p
}

fn to_dbfs(linear: f64) -> f64 {
    if linear <= 1e-12 {
        return -120.0;
    }
    round_to(20.0 * linear.log10(), 2)
}

/// Inspect a 16-bit or 24-bit uncompressed PCM WAV file from disk.
pub fn inspect_wav(path: &Path) -> Result<TrackReport, String> {
    let raw = fs::read(path).map_err(|e| format!("Failed to read {}: {e}", path.display()))?;
    let name = path
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or("unknown.wav");
    inspect_wav_bytes(name, &raw)
}

/// Inspect a 16-bit or 24-bit uncompressed PCM WAV payload from memory.
pub fn inspect_wav_bytes(name: &str, raw: &[u8]) -> Result<TrackReport, String> {
    if raw.len() < 44 || &raw[0..4] != b"RIFF" || &raw[8..12] != b"WAVE" {
        return Err("Not a valid RIFF WAVE file.".to_string());
    }

    let mut audio_format: u16 = 0;
    let mut channels: u16 = 0;
    let mut sample_rate: u32 = 0;
    let mut bits_per_sample: u16 = 0;
    let mut data_chunk: &[u8] = &[];

    let mut pos = 12usize;
    while pos + 8 <= raw.len() {
        let id = &raw[pos..pos + 4];
        let size = u32::from_le_bytes(raw[pos + 4..pos + 8].try_into().unwrap()) as usize;
        let start = pos + 8;
        let end = (start + size).min(raw.len());
        if id == b"fmt " && end - start >= 16 {
            audio_format = u16::from_le_bytes(raw[start..start + 2].try_into().unwrap());
            channels = u16::from_le_bytes(raw[start + 2..start + 4].try_into().unwrap());
            sample_rate = u32::from_le_bytes(raw[start + 4..start + 8].try_into().unwrap());
            bits_per_sample = u16::from_le_bytes(raw[start + 14..start + 16].try_into().unwrap());
        } else if id == b"data" {
            data_chunk = &raw[start..end];
        }
        pos = end + (size % 2);
    }

    if audio_format != 1 {
        return Err(format!("Unsupported WAV format {audio_format} (only PCM=1 supported)."));
    }
    if channels != 1 && channels != 2 {
        return Err(format!("Unsupported channel count {channels} (expected 1 or 2)."));
    }
    if bits_per_sample != 16 && bits_per_sample != 24 {
        return Err(format!("Unsupported bit depth {bits_per_sample} (expected 16 or 24)."));
    }
    if data_chunk.is_empty() || sample_rate == 0 {
        return Err("WAV file missing audio data or sample rate.".to_string());
    }

    let bps = (bits_per_sample / 8) as usize;
    let frame_bytes = bps * channels as usize;
    let num_frames = data_chunk.len() / frame_bytes;
    if num_frames == 0 {
        return Err("WAV file contains zero frames.".to_string());
    }

    let read_sample = |off: usize| -> f64 {
        if bits_per_sample == 16 {
            let s = i16::from_le_bytes([data_chunk[off], data_chunk[off + 1]]);
            s as f64 / 32768.0
        } else {
            let b0 = data_chunk[off] as i32;
            let b1 = (data_chunk[off + 1] as i32) << 8;
            let b2 = ((data_chunk[off + 2] as i8) as i32) << 16;
            (b0 | b1 | b2) as f64 / 8388608.0
        }
    };

    let mut peak = 0.0_f64;
    let mut sum_sq = 0.0_f64;
    let mut clipped: u64 = 0;
    let mut sum_l2 = 0.0_f64;
    let mut sum_r2 = 0.0_f64;
    let mut sum_lr = 0.0_f64;
    let mut sum_mid2 = 0.0_f64;
    let mut sum_side2 = 0.0_f64;

    let total_samples = (num_frames * channels as usize) as f64;
    for f in 0..num_frames {
        let base = f * frame_bytes;
        let l = read_sample(base);
        let r = if channels == 2 { read_sample(base + bps) } else { l };

        for ch in 0..channels {
            let s = if ch == 0 { l } else { r };
            let a = s.abs();
            if a > peak {
                peak = a;
            }
            if a >= 0.999 {
                clipped += 1;
            }
            sum_sq += s * s;
        }
        sum_l2 += l * l;
        sum_r2 += r * r;
        sum_lr += l * r;
        let mid = 0.5 * (l + r);
        let side = 0.5 * (l - r);
        sum_mid2 += mid * mid;
        sum_side2 += side * side;
    }

    let rms = (sum_sq / total_samples).sqrt();
    let peak_dbfs = to_dbfs(peak);
    let rms_dbfs = to_dbfs(rms);
    let crest_factor_db = round_to(peak_dbfs - rms_dbfs, 2);
    let clipped_pct = round_to((clipped as f64 / total_samples) * 100.0, 3);

    let stereo_correlation = if channels == 2 && sum_l2 > 1e-12 && sum_r2 > 1e-12 {
        round_to(sum_lr / (sum_l2 * sum_r2).sqrt(), 3)
    } else {
        1.0
    };
    let total_ms = sum_mid2 + sum_side2;
    let (mid_energy_pct, side_energy_pct) = if total_ms > 1e-12 {
        (
            round_to(sum_mid2 / total_ms * 100.0, 1),
            round_to(sum_side2 / total_ms * 100.0, 1),
        )
    } else {
        (100.0, 0.0)
    };

    let mut score: i32 = 100;
    let mut warnings = Vec::new();
    if clipped_pct > 0.05 {
        score -= 25;
        warnings.push(format!("Digital clipping detected ({clipped_pct:.3}% of samples >= -0.01 dBFS)."));
    } else if peak_dbfs > -0.3 {
        score -= 10;
        warnings.push(format!("Low peak headroom ({peak_dbfs:.2} dBFS > -0.30 dBFS)."));
    }
    if rms_dbfs < -30.0 {
        score -= 15;
        warnings.push(format!("Very quiet source (RMS {rms_dbfs:.2} dBFS < -30 dBFS)."));
    }
    if crest_factor_db < 6.0 && rms_dbfs > -30.0 {
        score -= 15;
        warnings.push(format!("Heavy dynamic compression (crest factor {crest_factor_db:.2} dB < 6.0 dB)."));
    }
    if channels == 2 && stereo_correlation < 0.0 {
        score -= 20;
        warnings.push(format!("Negative stereo L/R correlation ({stereo_correlation:.3}); phase cancellation risk."));
    }

    Ok(TrackReport {
        file: name.to_string(),
        sample_rate,
        channels,
        bits_per_sample,
        duration_sec: round_to(num_frames as f64 / sample_rate as f64, 2),
        peak_dbfs,
        rms_dbfs,
        crest_factor_db,
        clipped_pct,
        stereo_correlation,
        mid_energy_pct,
        side_energy_pct,
        readiness_score: score.clamp(0, 100) as u8,
        passed: warnings.is_empty(),
        warnings,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::f64::consts::PI;

    fn make_wav16(sr: u32, ch: u16, frames: usize, gen: impl Fn(usize) -> (f64, f64)) -> Vec<u8> {
        let data_size = (frames * ch as usize * 2) as u32;
        let mut out = Vec::with_capacity(44 + data_size as usize);
        out.extend_from_slice(b"RIFF");
        out.extend_from_slice(&(36 + data_size).to_le_bytes());
        out.extend_from_slice(b"WAVE");
        out.extend_from_slice(b"fmt ");
        out.extend_from_slice(&16u32.to_le_bytes());
        out.extend_from_slice(&1u16.to_le_bytes());
        out.extend_from_slice(&ch.to_le_bytes());
        out.extend_from_slice(&sr.to_le_bytes());
        out.extend_from_slice(&(sr * ch as u32 * 2).to_le_bytes());
        out.extend_from_slice(&(ch * 2).to_le_bytes());
        out.extend_from_slice(&16u16.to_le_bytes());
        out.extend_from_slice(b"data");
        out.extend_from_slice(&data_size.to_le_bytes());
        let clamp = |v: f64| -> i16 { (v.clamp(-1.0, 0.9999) * 32767.0).round() as i16 };
        for i in 0..frames {
            let (l, r) = gen(i);
            out.extend_from_slice(&clamp(l).to_le_bytes());
            if ch == 2 {
                out.extend_from_slice(&clamp(r).to_le_bytes());
            }
        }
        out
    }

    #[test]
    fn clean_clipped_and_phase_inverted() {
        let clean = make_wav16(44100, 2, 4410, |i| {
            let env = 0.25 + 0.25 * (i as f64 / 400.0).sin().powi(4);
            let s = env * (2.0 * PI * 440.0 * i as f64 / 44100.0).sin();
            (s, s * 0.9)
        });
        let r1 = inspect_wav_bytes("clean.wav", &clean).unwrap();
        assert_eq!(r1.clipped_pct, 0.0);
        assert!(r1.stereo_correlation > 0.9);

        let clipped = make_wav16(44100, 2, 4410, |i| {
            let s = 2.5 * (2.0 * PI * 440.0 * i as f64 / 44100.0).sin();
            (s, s)
        });
        let r2 = inspect_wav_bytes("clipped.wav", &clipped).unwrap();
        assert!(!r2.passed);
        assert!(r2.clipped_pct > 0.05);

        let phase = make_wav16(44100, 2, 4410, |i| {
            let s = 0.4 * (2.0 * PI * 440.0 * i as f64 / 44100.0).sin();
            (s, -s)
        });
        let r3 = inspect_wav_bytes("phase.wav", &phase).unwrap();
        assert!(!r3.passed);
        assert!(r3.stereo_correlation < 0.0);
    }
}
