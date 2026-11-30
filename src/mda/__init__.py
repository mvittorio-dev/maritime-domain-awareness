"""mda — AIS analytics for maritime domain awareness."""
from .ais import clean_ais, add_kinematics, detect_gaps, detect_teleports
from .behaviours import detect_loitering, detect_encounters, cable_proximity_events
from .anomaly import track_features, score_tracks
from .synthetic import make_scenario

__all__ = ["clean_ais", "add_kinematics", "detect_gaps", "detect_teleports", "detect_loitering",
           "detect_encounters", "cable_proximity_events", "track_features", "score_tracks",
           "make_scenario"]
__version__ = "0.1.0"
