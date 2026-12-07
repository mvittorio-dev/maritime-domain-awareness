# Learning with maritime-domain-awareness

These are the questions and exercises I use when teaching with this repo. They are meant for students, but anyone learning to work with AIS data is welcome to use them. Each question points to the code where the idea lives. The answer sketches are short and deliberately incomplete: try first, then open them. If you find a better answer or a mistake, please open an issue or a pull request.

**Before you start:** `pip install -e ".[dev]"`, then run `python examples/demo.py` (the synthetic Gulf of Finland scenario, with injected behaviours you can check against) and `python examples/real_ais_gothenburg.py` (one real day of AIS around Gothenburg, Danish Maritime Authority data). The real example is where the interesting problems appear, so use both.

**Levels:** ● foundations · ●● working with the code · ●●● open-ended

---

## 1. AIS data processing

### 1.1 ● How does AIS work, and how do you turn positions into trajectories? How do you handle missing messages, inconsistent timestamps, duplicates and GPS anomalies?

*Look at:* `clean_ais()`, `add_kinematics()` and `detect_teleports()` in [`src/mda/ais.py`](src/mda/ais.py).

<details><summary>Answer sketch</summary>

- **What AIS is.** The Automatic Identification System is a VHF radio broadcast from the ship.
  - *Dynamic* messages carry position, speed over ground (SOG), course (COG) and heading. They are sent every few seconds to minutes, depending on speed and manoeuvring.
  - *Static and voyage* messages (name, type, dimensions, destination) are sent less often and are entered by hand, so they are often wrong.
  - Reception is by shore stations (range of tens of km) or satellites (global, but with gaps and collisions in busy areas).
  - It is *self-reported*: transponders can be switched off, and positions can be spoofed or jammed.
- **Cleaning (`clean_ais`):**
  - drop invalid coordinates and the classic (0, 0);
  - drop MMSIs that are not 9 digits;
  - drop exact duplicates (the same message received by several stations);
  - sort by vessel and time.
- **Kinematics (`add_kinematics`).** Time gap, distance (haversine) and *implied speed* between consecutive fixes. Implied speed is the main tool for spotting bad fixes.
- **Building trajectories:**
  - split a vessel's messages into *segments* where the time gap exceeds a threshold (for example 30-60 minutes);
  - drop or flag jumps with impossible implied speed (`detect_teleports`);
  - resample or interpolate only *within* segments, never across a gap.
- **Watch out for:**
  - several receivers giving fixes one or two seconds apart with tiny position differences. These imply absurd speeds and are timing noise, hence `min_km` in `detect_teleports`;
  - shared or reused MMSIs (two ships, one ID);
  - timestamps in different clocks, or receiver time rather than transmit time.
</details>

### 1.2 ●● Clean the real data and measure the noise

1. Load `data/dma_ais_gothenburg_20170705.csv.gz` and run `clean_ais` and `add_kinematics`.
2. Plot the distribution of `dt_min`, the time between messages.
3. Run `detect_teleports` with `min_km=0` and with `min_km=0.5`, and compare the results.

Most of the "teleports" disappear. Explain what they were.

---

## 2. Anomaly detection

### 2.1 ● How would you detect dark gaps, loitering and suspicious ship-to-ship rendezvous? Which statistical and geospatial methods would you use?

*Look at:* `detect_gaps()` in `ais.py`, and `detect_loitering()`, `detect_encounters()` and `cable_proximity_events()` in [`behaviours.py`](src/mda/behaviours.py).

<details><summary>Answer sketch</summary>

- **Dark gaps.** A transmission gap longer than a threshold *while the vessel was underway*. Report where it vanished and reappeared, and the distance covered while dark: a long distance means a deliberate transit. The essential step is comparing with the **base rate**, meaning how often *other* vessels in the same area show gaps of that length (coverage holes). Welch et al. (2022) do this globally.
- **Loitering.** A sustained run of low speed (below about 2 kn) lasting hours, optionally within a radius, to separate anchoring from slow drift. Mask ports and designated anchorages, where loitering is normal.
- **Ship-to-ship encounters** (Miller et al., 2018). Two vessels within about 500 m, both slow, for at least about an hour. The code bins positions in time and uses a KD-tree to find close pairs efficiently, then joins consecutive bins into events.
- **Cable proximity.** Slow transit within a buffer of a cable or pipeline polyline, with the distance covered *along* it. This is the anchor-drag signature reported in several incidents.
- **Geospatial tools:**
  - a projected or local coordinate system, so distances are in km;
  - spatial indexes (KD-trees);
  - point-to-polyline distances;
  - gridded traffic density (`gridding.py`) to set what is normal in each area.
- **Statistics.** Thresholds from local distributions (percentiles per area and vessel type), and per-vessel unsupervised scores (`track_features` + `score_tracks`) for triage.
</details>

### 2.2 ●● Base rates in a real port

On the Gothenburg data, run `detect_gaps` with `min_gap_hours` of 0.5, 1, 2 and 4, and count the events and the vessels involved. Then map where the gaps begin.

Most of them sit at the edges of the extract. Why? What would you have to do before you could call any of these gaps "going dark"?

<details><summary>Hint</summary>

The extract is cut to a box around the port, so a vessel leaving the box "disappears". Coverage edges, ports and moored vessels create most gaps. A fair test compares a vessel's gap behaviour with that of similar vessels in the same area and time, and excludes gaps that start near the edge of coverage.
</details>

---

## 3. Risk assessment near critical infrastructure

### 3.1 ● How would you build an anomaly-scoring system for vessels near critical maritime infrastructure? How do you tell genuinely unusual behaviour from normal operations?

*Look at:* `cable_proximity_events()`, `track_features()` and `score_tracks()` in [`anomaly.py`](src/mda/anomaly.py), and the traffic density rasters in `gridding.py`.

<details><summary>Answer sketch</summary>

- **Start from what is normal.** Build density maps and statistics of speed, heading and dwell time per area, vessel type and season. A score should express how unusual behaviour is *for that place and that kind of ship*.
- **Combine transparent indicators** rather than relying on one black box. For example:
  - minutes inside the cable buffer at low speed;
  - kilometres travelled along the cable;
  - a recent AIS gap near the zone;
  - an anchor-down navigational status while underway;
  - a mismatch between the declared destination and the route;
  - an unusual flag or ownership history (from other sources).

  Weight them, and keep each component visible to the analyst.
- **Use machine learning for triage.** The Isolation Forest (`score_tracks`) ranks vessels for a second look. On its own it cannot say *why* something is unusual, and rare-but-legitimate vessels (survey ships, cable-repair vessels, dredgers, fishing boats) rank high.
- **Normal operations to whitelist or model:**
  - fishing and anchoring areas;
  - pilot boarding grounds;
  - maintenance, survey and repair vessels working *on* the cable;
  - bad-weather sheltering, which produces slow drift.
- **Evaluation.** There are few labelled incidents, so measure precision on analyst-reviewed alerts and track the alert load per day. Test the scores on *other* periods and areas.
- **Output.** A short ranked list with reasons, not a binary verdict.
</details>

### 3.2 ●●● Design an alert rule an operations centre could live with

Using the synthetic scenario, design a rule that combines `cable_proximity_events` with a recent AIS gap and a minimum distance along the cable. Then estimate how many alerts per day the rule would raise in real traffic, using the Gothenburg day as a stand-in with a made-up cable line through the fairway. Adjust the rule until the alert load is manageable, and write down what you gave up in sensitivity.

---

## 4. Going further

- ●●● **Spoofing patterns.** Simulate a GNSS spoofing event in which several vessels "jump" to the same location (a typical pattern near some coasts). Write a detector for many vessels teleporting to a common point at the same time.
- ●●● **Fusion with SAR.** Use the sibling repo [s1s2-small-objects](https://github.com/mvittorio-dev/s1s2-small-objects): match Sentinel-1 ship detections with AIS to find vessels that were present but not transmitting.
- ●●● **Responsible use.** An AIS gap list can damage the reputation of crews and companies. Which innocent explanations must be ruled out, and how should findings be worded?

## Further reading

The references in the [README](README.md#references): Miller et al. (2018) on encounter and loitering signatures, Welch et al. (2022) on AIS disabling, Riveiro et al. (2018) for a review of maritime anomaly detection, and Liu et al. (2008) for the Isolation Forest.
