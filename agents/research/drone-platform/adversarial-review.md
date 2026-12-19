# Adversarial review of the drone pick (DP thread, 2026-12-17 19:55 PT)

Up: [drone-platform](README.md). Corey asked for an adversarial review of: M400 + MotionCam-3D L + nav camera, one battery, no dock/tether/total station.

**Verdict: the parts are defensible, but the case for having a drone is weak on the objects D36 says to design for, and two gaps would draw a judge's attention.**

## Attacks, strongest first

1. **On ground-friendly objects the drone barely moves the score.** Fusion results (`agents/research/fusion/README.md`): concave machine, ground only 48.15 % at 3 mm, ground + drone 49.66–49.94 % (+1.5 pts). The drone pays off on the 787 slab (45.1 → 74.8 %), which D36 calls a red herring. So the drone is justified by D27 (versatility), not by score. The write-up must say that, or it reads as $37k+ for 1.5 points.
2. **No gimbal in the BOM, but the Sim points the scanner anywhere.** Stances tilt 25–70° and look down at tops; the nav camera now assumes the airframe yaws freely "while the scanner points on its own gimbal". The air group has no gimbal line, and a 1.1 kg MotionCam-L on a third-party gimbal (Gremsy class, ~1–1.5 kg) is unmodelled mass, cost and integration. Fix: add the gimbal and its mass, or constrain the Sim to fixed-mount pointing via airframe pitch/yaw only.
3. **DJI indoor autonomy is unproven.** The M400 has no published GNSS-denied mission mode; it can't fuse an external pose, so the nav camera fixes only correct the map, not the flight. Vision positioning needs floor texture and light (±0.3 m published); the Sim's 0.10 m hover σ is the optimistic reading. DJI avoidance may be limited in attitude mode, which undercuts D30.
4. **Sim realism gaps on the scanner.** Captures are instantaneous: no airframe motion during the structured-light exposure, no downwash vibration, no time-sync error between nav camera and scanner. All three hurt a 3 mm target.
5. **Nav camera σ is assumption-led.** 0.3 px centroid, geometry factor 3 and 1 mm lever arm are not measured, and the targets are panels every 8 m on walls the Sim places. ICP does the heavy lifting; on smooth surfaces ICP is weakest, which is where the nav camera fell 2.9 pts behind the total station.
6. **Battery numbers are derived.** 40 min with 2.1 kg (plus any gimbal) is m^1.5 scaling from DJI's 53 min with an H30T; no payload curve is published. A 20 % shortfall shrinks every job.
7. **Safety indoors.** A 9.7 kg aircraft with 25-inch props near the object; the rocket run still logged 3 contact events in unseen space.
8. **Alternatives not tested.** For ground-friendly objects (≤ 4 m tall), a Spot arm or a mast scanner could see tops with no aircraft at all. The drone only clearly wins on tall objects.

## What survives

- No tether, no dock, no total station: consistent with D33, D38 and D34/D35, and the nav camera matched the total station on both feature-rich objects.
- M400 is the longest-endurance airframe found that carries the sensor, and its wire-sensing radar is the only vendor-published thin-obstacle figure (D30).
- Active structured light is the right sensor class for plain matte skin; photogrammetry and lidar payloads miss 3 mm.

## Recommended actions

1. Add a gimbal line (or constrain pointing) and re-run with its mass in the endurance.
2. Put the drone's marginal value per object in the write-up, framed as versatility (D27).
3. Run the Spot-arm/mast-top alternative on the machine as a control.
4. Model exposure-time motion and a hover σ of 0.3 m once, to see how much 3 mm coverage survives.
