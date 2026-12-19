# Repository preparation

- Retained the supplied Python modules and synthetic demonstration video. The tracker, calibration, physics engine, exporter, plot widgets and synthetic generator remain unchanged.
- Changed the launcher to use the repository virtual environment or Python on PATH instead of a personal Anaconda installation.
- Updated the logo path to match the supplied WebP asset; removed a personal tutorial-sharing link from the public copy.
- Updated optional screenshot mode to use the red-ball preset, write to a local path and close the worker thread through the window's close handler.
- Added a guard against duplicate/backward frame samples entering the physics history. Restored force fields and table speed/radius values when recalculating history after calibration. The numerical formulas are unchanged.
- Replaced the base OpenCV package with the contrib headless distribution, which includes CSRT without a second GUI toolkit. Pinned direct dependencies for a proposed Python 3.12 environment.
- Added documentation, validation tools, tests, a CI workflow and ignore rules.
- Excluded the previous virtual environment, build outputs, alternate logo and lab thumbnail/mask images (not required for the application; permissions and provenance not established). No full real laboratory recording or tournament report was provided in the usable uploads.
