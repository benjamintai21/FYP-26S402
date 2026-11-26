"""Compatibility facade re-exporting synthetic dataset generator from controls.ml.pipeline."""
from controls.ml.pipeline import generate

__all__ = ['generate']

if __name__ == "__main__":
    from controls.ml.config import DATA_PATH
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    data = generate()
    data.to_csv(DATA_PATH, index=False)
    print(f"Wrote {len(data)} rows to {DATA_PATH}")
