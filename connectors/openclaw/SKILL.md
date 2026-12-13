---
name: omniagent-evidence
description: Check structured README benchmark tables against source evidence before final delivery.
---

Run the host-installed CLI with explicitly selected fields:

`python -B -m omniagent.bridge_cli check --source results.csv --claims README.md --keys model:model,version:version --value accuracy:accuracy --citation ref --format markdown`

Exit 0 means every parsed claim passed; 1 means review needed; 2 is configuration/input error. Preserve line diagnostics and suggestions. Do not change data or references without the user's instruction. A model's voluntary tool call is not a final delivery gate: the host must call EvidenceVerifier.verify on the actual final records against its own policy.
