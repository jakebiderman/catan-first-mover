# Reproduce every number, figure and the paper from data/.
.PHONY: all analysis paper clean
all: paper

analysis: analysis/results.json
analysis/results.json: data/games.csv.gz data/leaderboard_ratings.csv.gz analysis/analysis.py
	python analysis/analysis.py

paper/catan_turn_order.tex: analysis/results.json analysis/make_tex.py
	python analysis/make_tex.py

paper: paper/catan_turn_order.tex
	cd paper && latexmk -pdf -interaction=nonstopmode catan_turn_order.tex && latexmk -c

clean:
	cd paper && latexmk -C
