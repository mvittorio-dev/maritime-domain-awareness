import numpy as np

R_KM = 6371.0088
KM_PER_NM = 1.852


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi = p2 - p1; dl = np.radians(np.asarray(lon2) - np.asarray(lon1))
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * R_KM * np.arcsin(np.sqrt(a))


def to_local_km(lat, lon, lat0, lon0):
    """Equirectangular projection (fine for regional AOIs of a few hundred km)."""
    x = (np.asarray(lon) - lon0) * 111.320 * np.cos(np.radians(lat0))
    y = (np.asarray(lat) - lat0) * 110.574
    return x, y


def point_to_polyline_km(px, py, line_xy):
    """Minimum distance from points to a polyline, all in local km."""
    px = np.asarray(px)[:, None]; py = np.asarray(py)[:, None]
    a = line_xy[:-1]; b = line_xy[1:]
    ab = b - a; L2 = (ab ** 2).sum(1)
    t = np.clip(((px - a[:, 0]) * ab[:, 0] + (py - a[:, 1]) * ab[:, 1]) / np.maximum(L2, 1e-12), 0, 1)
    cx = a[:, 0] + t * ab[:, 0]; cy = a[:, 1] + t * ab[:, 1]
    return np.sqrt((px - cx) ** 2 + (py - cy) ** 2).min(1)
