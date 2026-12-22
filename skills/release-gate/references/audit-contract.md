# Release audit specification

Copy [templates/release-spec.yaml](../../../templates/release-spec.yaml) into the campaign directory and replace every placeholder with the current platform's verified requirements.

Path behavior:

- Relative paths under `media[].ref` and `subtitles[].ref` resolve from the campaign directory.
- The campaign directory must contain `campaign.yaml`, `claims.csv`, `rights.csv` and `ai-manifest.csv`.
- Gate records may be anywhere under the campaign directory, but each must match `schemas/gate-record.schema.json`.
- `release_date` defaults to today. Use an explicit ISO date when reproducing an audit.

Automatic checks:

- campaign schema and required files;
- claims statuses;
- rights status and expiry;
- AI human review, terms review and disclosure status;
- prior G1–G4 gate status;
- SRT decoding, chronology, overlap, line count, line length and characters per second;
- local media existence and file hashes;
- ffprobe streams, dimensions, duration and video codec;
- optional EBU R128 integrated loudness through ffmpeg.

The script never certifies that a claim is true or that a license covers every intended use. A human must review the evidence, rights documents, platform rules, actual content and publishing authority.
