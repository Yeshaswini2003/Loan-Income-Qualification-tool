import subprocess
import sys
from pathlib import Path


def test_sample_pdfs_are_deterministic(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts" / "make_sample_pdfs.py"
    output_dirs = [tmp_path / "first", tmp_path / "second"]

    generated = []
    for output_dir in output_dirs:
        output_dir.mkdir()
        subprocess.run(
            [sys.executable, str(script)],
            cwd=output_dir,
            check=True,
            capture_output=True,
            text=True,
        )
        generated.append({
            path.name: path.read_bytes()
            for path in (output_dir / "examples" / "pdfs").glob("*.pdf")
        })

    assert generated[0] == generated[1]
    assert set(generated[0]) == {
        "paystub_jane_sample.pdf",
        "paystub_mismatch.pdf",
        "w2_jane_sample.pdf",
    }
