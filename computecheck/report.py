"""Plain, self-contained lines for speech and terminal output."""


def render(report: dict) -> str:
    verdicts = {
        "reproduced": "Reproduced CrispASR #706. The fix passed all controls.",
        "not_reproduced": "CrispASR #706 did not reproduce as expected. Inspect the rows below.",
        "match": "All observed worker counts matched.",
        "mismatch": "A worker count differed from its setting.",
        "inconclusive": "Inconclusive. The evidence is incomplete or inconsistent.",
    }
    lines = [
        f"ComputeCheck. {verdicts[report['result']]}",
        f"{len(report['cases'])} cases. {report['repeats']} trials per case.",
        "Counts are distinct Linux threads executing the primary CPU graph.",
        "Auto selects a device on a CPU-only build. CPU selects the CPU explicitly.",
        "Requested 0 selects the default of 4 workers.",
    ]
    for row in report["cases"]:
        observed = ", ".join(str(t["observed"]) for t in row["trials"])
        lines.append(f"{row['revision']}, {row['mode']}. Requested {row['requested']}. "
                     f"Expected {row['expected']}. Observed {observed}. {row['status']}.")
        if "control_issue" in row:
            lines.append(row["control_issue"])
    env = report["environment"]
    lines.extend([
        f"Setup took {report['setup_seconds']:.3f} seconds. "
        f"All probes took {report['probe_seconds']:.3f} seconds including process startup.",
        f"Started {report['started_utc']}. {env['system']}. {env['cpu']}. "
        f"{env['allowed_logical_cpus']} logical CPUs available.",
        f"Python {env['python']}. CMake {env['cmake']}. {env['compiler']}.",
    ])
    for name, source in report["sources"].items():
        lines.append(f"{name.capitalize()} source commit {source['commit']}.")
    return "\n".join(lines)
