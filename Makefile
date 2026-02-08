PYTHON ?= python3
SEED ?= 2026
FPS ?= 10
FER_EVENT ?= Saudi Arabian Grand Prix
FER_ROUNDS ?= 24
FER_EPISODES_PER_ROUND ?= 96
FER_FQI_ITERS ?= 120
FER_EVAL_EPISODES ?= 5
REPLAY ?=
OUTPUT_SLUG ?= Saudi_Arabian_Grand_Prix__fer_ai_replay

.PHONY: demo demo-pipeline demo-validate demo-rl fer-ai-targets fer-ai-train fer-ai-replay

demo:
	$(PYTHON) season_sim/demo/run_demo.py --seed $(SEED) --fps $(FPS)

demo-pipeline:
	$(PYTHON) season_sim/demo/run_demo.py --seed $(SEED) --fps $(FPS) --no-viewer

demo-validate:
	$(PYTHON) season_sim/sim/validate_reconstruction.py --mini-season

demo-rl:
	$(PYTHON) -m season_sim.rl.train_offline --seed $(SEED) --out-dir season_sim/rl/out/offline_fqi/mini_season_seed$(SEED)

fer-ai-targets:
	$(PYTHON) -m season_sim.rl.export_event_targets --event "$(FER_EVENT)"

fer-ai-train:
	$(PYTHON) -m season_sim.rl.train_fer_ai --event "$(FER_EVENT)" --rounds $(FER_ROUNDS) --episodes-per-round $(FER_EPISODES_PER_ROUND) --fqi-iters $(FER_FQI_ITERS) --eval-episodes $(FER_EVAL_EPISODES) --seed $(SEED)

fer-ai-replay:
	$(PYTHON) season_sim/webapp/data/prepare_race_frames.py --event "$(FER_EVENT)" --fps $(FPS) --fer-ai-replay "$(REPLAY)" --output-slug "$(OUTPUT_SLUG)"
