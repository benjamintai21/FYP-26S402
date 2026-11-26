"""Compatibility facade re-exporting XGBoost trainer from controls.ml.pipeline."""
from controls.ml.config import DATA_PATH, FEATURES, MODEL_PATH
from controls.ml.pipeline import main

__all__ = ['DATA_PATH', 'FEATURES', 'MODEL_PATH', 'main']

if __name__ == "__main__":
    main()
