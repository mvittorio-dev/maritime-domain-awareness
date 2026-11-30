"""Track-level unsupervised anomaly scoring."""
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler

from .ais import add_kinematics


def track_features(df):
    """One row per vessel: speed profile, turning, gaps and slow-time share."""
    d = add_kinematics(df) if "dt_min" not in df else df
    d = d.copy()
    if "cog" in d:
        dc = d.groupby("mmsi")["cog"].diff().abs()
        d["turn"] = np.minimum(dc, 360 - dc)
    else:
        d["turn"] = 0.0
    g = d.groupby("mmsi")
    f = pd.DataFrame({
        "mean_sog": g["sog"].mean(), "sd_sog": g["sog"].std(),
        "share_slow": g["sog"].apply(lambda s: (s < 3).mean()),
        "mean_turn": g["turn"].mean(),
        "max_gap_h": g["dt_min"].max() / 60,
        "n_gaps_2h": g["dt_min"].apply(lambda s: (s > 120).sum()),
        "max_implied_kn": g["implied_kn"].max(),
    }).fillna(0)
    return f


def score_tracks(features, contamination=0.05, random_state=0):
    """IsolationForest anomaly score (higher = more anomalous), ranked."""
    X = RobustScaler().fit_transform(features)
    iso = IsolationForest(n_estimators=300, contamination=contamination, random_state=random_state).fit(X)
    s = pd.Series(-iso.score_samples(X), index=features.index, name="anomaly_score")
    return s.sort_values(ascending=False)
