use std::env;
use std::path::PathBuf;
use std::process;

use stem_split_qa::inspect_wav;

fn main() {
    let args: Vec<String> = env::args().skip(1).collect();
    if args.len() < 2 || args[0] != "inspect" {
        eprintln!("Usage: stem-split-qa inspect <file.wav>");
        process::exit(2);
    }
    let path = PathBuf::from(&args[1]);
    match inspect_wav(&path) {
        Ok(r) => {
            println!(
                "[{}] {} ({} Hz, {}ch, {}-bit, {:.2}s) Score={}/100 Peak={:.2}dBFS RMS={:.2}dBFS Clip={:.3}% Corr={:.3}",
                if r.passed { "PASS" } else { "WARN" },
                r.file,
                r.sample_rate,
                r.channels,
                r.bits_per_sample,
                r.duration_sec,
                r.readiness_score,
                r.peak_dbfs,
                r.rms_dbfs,
                r.clipped_pct,
                r.stereo_correlation
            );
            for w in &r.warnings {
                println!("       ! {w}");
            }
            process::exit(if r.passed { 0 } else { 1 });
        }
        Err(e) => {
            eprintln!("error: {e}");
            process::exit(2);
        }
    }
}
