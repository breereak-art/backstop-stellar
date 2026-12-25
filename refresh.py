"""Embed numeric local test vectors into the offline viewer."""

from pathlib import Path
import re, json, sys

log = Path(sys.argv[1]).read_text()
assert "6 passed; 0 failed" in log
data = {
    k: json.loads(re.search(k + r"=(\[.*\])", log)[1])
    for k in ("handoff", "contribution")
}
html = Path("local.html")
html.write_text(
    re.sub(
        r"/\*DATA\*/.*?/\*END\*/",
        "/*DATA*/" + json.dumps(data) + "/*END*/",
        html.read_text(),
    )
)
