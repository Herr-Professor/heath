PYTHON ?= python3
SEED ?= 2026
FPS ?= 10

.PHONY: demo demo-pipeline demo-validate demo-rl

demo:
	$(PYTHON) season_sim/demo/run_demo.py --seed $(SEED) --fps $(FPS)

demo-pipeline:
	$(PYTHON) season_sim/demo/run_demo.py --seed $(SEED) --fps $(FPS) --no-viewer

demo-validate:
	$(PYTHON) season_sim/sim/validate_reconstruction.py --mini-season

demo-rl:
	$(PYTHON) -m season_sim.rl.train_offline --seed $(SEED) --out-dir season_sim/rl/out/offline_fqi/mini_season_seed$(SEED)
