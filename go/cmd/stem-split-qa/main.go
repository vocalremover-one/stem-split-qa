package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"os"

	stemsplitqa "github.com/vocalremover-one/stem-split-qa/go"
)

func main() {
	if len(os.Args) < 3 || os.Args[1] != "inspect" {
		fmt.Fprintln(os.Stderr, "Usage: stem-split-qa inspect [--json] <file.wav>")
		os.Exit(2)
	}
	fs := flag.NewFlagSet("inspect", flag.ExitOnError)
	asJSON := fs.Bool("json", false, "Emit JSON output")
	_ = fs.Parse(os.Args[2:])
	if fs.NArg() < 1 {
		fmt.Fprintln(os.Stderr, "Usage: stem-split-qa inspect [--json] <file.wav>")
		os.Exit(2)
	}
	rep, err := stemsplitqa.InspectWAV(fs.Arg(0))
	if err != nil {
		fmt.Fprintln(os.Stderr, "error:", err)
		os.Exit(2)
	}
	if *asJSON {
		b, _ := json.MarshalIndent(rep, "", "  ")
		fmt.Println(string(b))
	} else {
		fmt.Printf("[%s] %s (%d Hz, %dch, %d-bit, %.2fs) Score=%d/100 Peak=%.2fdBFS RMS=%.2fdBFS Clip=%.3f%% Corr=%.3f\n",
			map[bool]string{true: "PASS", false: "WARN"}[rep.Passed],
			rep.File, rep.SampleRate, rep.Channels, rep.BitsPerSample, rep.DurationSec,
			rep.ReadinessScore, rep.PeakDBFS, rep.RMSDBFS, rep.ClippedPct, rep.StereoCorrelation)
		for _, w := range rep.Warnings {
			fmt.Printf("       ! %s\n", w)
		}
	}
	if !rep.Passed {
		os.Exit(1)
	}
}
