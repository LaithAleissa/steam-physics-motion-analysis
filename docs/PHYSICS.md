# Physics and numerical methods

## Calibration and coordinates

A ruler of known length \(L\) spanning \(d\) pixels gives the scale \(s=L/d\) (m/px). With origin \((u_0,v_0)\), the position is

\[
x=s(u-u_0),\quad y=s(v_0-v).
\]

Time is the frame index divided by the reported FPS. The method assumes a fixed camera, motion in the calibrated plane, negligible perspective distortion, and a reliable constant frame rate.

## Kinematics

The engine computes \(r=\sqrt{x^2+y^2}\), \(\theta=\operatorname{atan2}(y,x)\), and angular velocity by a backward finite difference of angle after correcting jumps across ±π. It averages the last five angular velocities by default. The first raw angular velocity is initialized to zero. Angle unwrapping assumes less than π rotation between sampled positions.

The position and radius are also averaged over trailing windows. Speed is estimated as
\[
v=\sqrt{(\Delta\bar r/\Delta t)^2+(\bar r\,\omega)^2}.
\]
The radius exported to CSV is the unsmoothed radius; the x/y CSV values are also unsmoothed, although the plotted x/y use moving averages.

## Mass-based correction and force

The normal GUI supplies the orbiting mass \(m\) and hanging mass \(M\) to the engine, so the optional correction in the engine is active in ordinary GUI use. It assumes tension approximately \(Mg\) and \(m r\omega^2\approx Mg\), with \(g=9.81\,\mathrm{m/s^2}\). It calculates
\[
\omega_{\rm th}=\operatorname{sign}(\bar\omega)\sqrt{Mg/(mr)},\quad
\omega=c\bar\omega+(1-c)\omega_{\rm th},
\]
where \(c=0.5+0.3k/w\) for window length \(w\) and current sample count \(k\le w\). The implementation chooses a positive sign for a zero measured angular velocity. The correction is skipped if masses are absent, ball mass is nonpositive, or radius is too small.

The reported radial term is \(a_c=r\omega^2\); reported forces are \(F_c=ma_c\), \(F_g=Mg\). These are not independent measurements of force. On a changing-radius orbit the total radial acceleration also contains \(\ddot r\), and the hanging mass can accelerate. The assumption of quasi-steady tension can fail.

**Do not use GUI-corrected angular velocity or force to independently verify the same theoretical relation used in their calculation.** For an uncorrected analysis, call `PhysicsEngine.add_point(t,x,y)` without the optional masses, or recompute from exported positions and times. The GUI has no correction-off toggle in this version. The synthetic benchmark intentionally omits masses and tests tracking/kinematics, not force balance.

## Measurement limitations

- Color thresholds, occlusion, motion blur, shadows, reflections and border exclusion can cause lost or biased tracks. Bounding-box centers are approximate object centers.
- A fixed 0.5 m inter-sample jump filter in the GUI rejects some observations. Missing frames and tracker failures can affect derivatives; restart tracking rather than seeking backward during a run.
- Moving averages introduce delay and attenuate transients. Differentiation amplifies noise. No calibrated uncertainty budget or real-world accuracy study is included.
- The synthetic spiral is prescribed geometry, not a numerical solution of the physical two-mass system. It must not be treated as evidence of force-law validity.
- The application is an educational prototype, not a calibrated laboratory instrument.
