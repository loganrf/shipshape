# Phase 5, step R5: OpenFOAM resistance case (CF-01 to CF-11)

Shipshape writes a complete OpenFOAM case for the calm-water resistance of the hull. You run the
case with OpenFOAM on your computer. Then Shipshape reads the forces and gives RT, CT and PE, the
mesh study, and a chart with the CFD points and the Holtrop curve.

Results are not from approved software. Check them before design use.

## 1. Install OpenFOAM

The case is for **openfoam.org 13** (the OpenFOAM Foundation release). It also runs on
openfoam.org 11 and 12. It is not for the ESI release (openfoam.com, v2406 and similar): the
solver and some dictionaries have other names there.

We chose openfoam.org 13 because its solver module `incompressibleVoF` (run by `foamRun`) is the
solver of the DTCHull ship tutorial, it installs from one apt package, and the release is current.

**Ubuntu 22.04, 24.04 or 26.04** (see [openfoam.org/download/13-ubuntu](https://openfoam.org/download/13-ubuntu/)):

```sh
sudo sh -c "wget -O - https://dl.openfoam.org/gpg.key > /etc/apt/trusted.gpg.d/openfoam.asc"
sudo add-apt-repository "http://dl.openfoam.org/ubuntu main dev"
sudo apt update
sudo apt -y install openfoam13
echo ". /opt/openfoam13/etc/bashrc" >> ~/.bashrc
```

Open a new terminal. `foamRun -help` must print a usage message.

**Windows:** install WSL 2 with Ubuntu 24.04 (`wsl --install -d Ubuntu-24.04` in PowerShell),
then do the Ubuntu steps in the Ubuntu terminal. Put the case in the Linux file system (for
example `~/cases`), not on `C:`: OpenFOAM is much slower on `/mnt/c`.

**macOS:** use a Linux virtual machine or Docker. See the "Run on macOS" page of openfoam.org.

**Docker (any computer):** we tested the cases with the image `openfoam/openfoam11-paraview510:11`:

```sh
docker run --rm -v "$PWD":/case -w /case --entrypoint bash openfoam/openfoam11-paraview510:11 \
    -c ". /opt/openfoam11/etc/bashrc; ./Allrun"
```

## 2. Write the case

**Plugin:** entry `cfd` (OpenFOAM resistance), **Step** "Make the OpenFOAM case". The case goes in a folder of the
plugin's export folder (the folder that you approved at install). **Python:**

```sh
shipshape cfd-case design.sc --hull Hull (--draft 1.2 | --loading l.json --condition C) \
    --speeds 8,9,10 --out hull-openfoam [--np 4] [--mesh-study] [--cells 16] [--layers 3]
```

| Field (plugin) | Option (Python) | Default | What it does |
| --- | --- | --- | --- |
| Hull bodies | `--hull` | the assembly's envelope | The closed hull. The STL is the full hull. |
| Draft / Loading condition | `--draft` / `--condition` | | The floating position: the draft at AP and FP (trim). Heel is left out. |
| Speeds (kn) | `--speeds` | 9 | One run for each speed. |
| Case folder name | `--out` | hull-openfoam | |
| Background cells per LWL | `--cells` | 16 | h0 = LWL / cells. The base mesh. |
| Refinement level at the hull | `--hull-level` | 4 | Hull cells of h0 / 2^level. |
| Prism layers on the hull | `--layers` | 3 | Layers for the wall functions. With 0 the friction is much too low (see section 5). |
| Iterations of each run | `--iterations` | 2000 | Local time steps (LTS) to a steady state. |
| Processors for each run | `--np` | 1 | More than 1: `decomposePar` and `mpirun`. |
| Full width | `--full` | off | Default: the port half with a symmetry plane at y = 0. |
| Mesh study | `--mesh-study` | off | Adds a coarse and a fine mesh (h0 ratio √2) at the design speed (CF-11). |
| Design speed | `--design-speed` | the middle speed | The speed of the mesh study. |

The case folder:

```
hull-openfoam/
  Allrun                  makes the meshes, then runs each speed
  Allclean                removes the meshes and the results
  README.txt              the meshes and the runs
  shipshape-cfd.json      the case description, for cfd-import
  mesh/                   blockMesh + snappyHexMesh (and mesh-coarse/, mesh-fine/ for the study)
  run-09.00kn/            one run: 0/, constant/, system/, Allrun, forces.dat
```

## 3. Run the case

```sh
cd hull-openfoam
./Allrun
```

Each run writes `log.*` files in its folder. At its end, the run's `Allrun` copies the forces to
`forces.dat` in the run folder. Look at the end of `forces.dat`: the force must be steady. If it
is not, set a larger `endTime` in `system/controlDict` of the run and run `./Allrun` in the run
folder again (it starts from the last time).

## 4. Read the results

**Plugin:** entry `cfd` (OpenFOAM resistance), **Step** "Read the results". Give the case folder name. Give the hull too, to
get Holtrop at the same speeds on the chart. **Python:** `shipshape cfd-import hull-openfoam
[--out cfd.json|.csv]`.

For each run: RT, the pressure and the viscous part RP and RV (kN), CT = RT / (½ ρ V² S), CF of
ITTC-1957, the vertical force Fz, PE, and the spread of RT over the last 10 % of the iterations.
A spread above 2 % gives a note: run longer. The mean of the last 10 % of the iterations is
the result. With a mesh study: the convergence ratio R = (S2 − S1) / (S3 − S2) of CT (1 fine,
2 medium, 3 coarse; ITTC 7.5-03-01-01). For 0 < R < 1 (monotonic convergence): the order p, the
error of the fine mesh and the extrapolated CT.

S is the wetted area of the hull at rest (from the hydrostatics), the same S as in `resistance`.

## 5. The case

| Item | Value |
| --- | --- |
| Solver | `foamRun`, solver module `incompressibleVoF`; `localEuler` time scheme (LTS), maxCo 10 |
| Turbulence | k-ω SST; wall functions (`nutUSpaldingWallFunction`, `kqRWallFunction`, `omegaWallFunction`); inlet turbulence 1 %, νt/ν = 50 |
| Frame | x forward, y to port, z up. Origin: AP on the waterplane. The free surface is z = 0 |
| Hull | Fixed at the draft and trim of the condition (no free sinkage and trim in this version) |
| Domain | x from 2.5 LWL aft of the waterline to 1 LWL ahead, y to 1.5 LWL, z from −1.5 LWL to +0.5 LWL |
| Boundaries | inlet (ahead): fixed velocity −V; outlet: `outletPhaseMeanVelocity`, `variableHeightFlowRate`; atmosphere: total pressure 0; bottom and side: symmetry planes; y = 0: symmetry plane (half) |
| Mesh | blockMesh cubes of h0 (the free surface is a cell face); snappyHexMesh boxes: Kelvin wake (level 1), near field (level 2), free surface ±0.015 LWL (level 3); hull (level 4) with 3 layers |
| Water | ρ and ν of the design density (ITTC 7.5-02-01-03); air ρ 1, ν 1.48e-5 |
| Outputs | `forces` (pressure and viscous force and moment on the hull), `waveCut` (interfaceHeight at y = B/2 + 0.05 LWL, 25 points) |

The dictionaries have both the openfoam.org 13 names (`nCorrectors`, `MULES { nIter }`) and the
11/12 names (`nAlphaCorr`, `nLimiterIter`) of the alpha controls. Each release ignores the other names.

## 6. Validation (V-09): Wigley hull

V-09 asks for the Wigley hull: CT within 5 % of the test data at Fn 0.25 to 0.40, and a mesh study
that converges. We ran the Wigley hull (L 2.5 m, B 0.25 m, T 0.156 m, fixed, fresh water 20.9 °C)
in OpenFOAM 11 (Docker, 4 cores) with the default case settings.

Fn 0.289 (2.782 kn), base mesh (h0 = L/16, hull level 4, 250 000 cells, port half), 1500
iterations (about 13 minutes on 4 cores). Mean of the last 150 iterations (RT spread 1.2 %):

| Case settings | CP × 1000 (pressure) | CV × 1000 (friction) | CT × 1000 |
| --- | --- | --- | --- |
| No prism layers, `nutkWallFunction` | 0.89 | 2.22 | 3.10 |
| 3 prism layers, `nutkWallFunction` | 0.77 (not steady) | 2.91 | 3.68 |
| **3 prism layers, `nutUSpaldingWallFunction` (the default)** | **1.38** | **3.17** | **4.55** |
| Test data, fixed model (Kajitani 1983) | 1.22 | | |
| ITTC-1957 CF; (1+k) CF with k = 0.1 (estimate) | | 3.60; 3.96 | 5.18 (estimate) |

The test data: the University of Tokyo 2.5 m model, fixed, from Kajitani et al. (1983), "The
summary of the cooperative experiment on Wigley parabolic model in Japan" (DTIC ADP003037). The
paper gives the pressure resistance coefficient CP = RP / (½ ρ V² S) of the fixed model. We use
CP for the wave part and ITTC-1957 CF with a form factor for the friction part.

**Status: V-09 is not met yet.** The case runs from end to end in OpenFOAM, and `cfd-import`
reads it. On the base mesh, CP is 13 % above the test data and the friction part is 20 % below
(1+k) CF, so CT is about 12 % below the estimate. The first two rows show why the default has
prism layers and the Spalding wall function: without them the friction was 40 % too low. The next
step for V-09 is the mesh study (`--mesh-study`) and the speeds Fn 0.25 to 0.40. A fine mesh
(h0 = L/22.6) has about 3 times the cells and takes some hours on 4 cores, so we did not run it
in the build container. Run it on your computer, and use CFD results only with a mesh study.

## 7. Limits

- The hull is fixed. A free hull sinks and trims at speed; for Fn above about 0.3 this changes RT.
  The case gives the vertical force Fz, so you can see how large the effect is.
- No propeller, no appendages other than those in the hull body, no wind.
- Full-scale cases need a fine mesh near the hull (y+ 30 to 300 with wall functions). Check y+
  with `foamPostProcess -solver incompressibleVoF -func yPlus -latestTime` in a run folder.
- A plugin cannot run OpenFOAM: you run it. A plugin also cannot look for a file, so the cfd entry (step Read the results)
  reads the `forces.dat` that `Allrun` writes. If you run `foamRun` by hand, copy the forces
  there, or use `shipshape cfd-import` (it also reads `postProcessing/forces`).
