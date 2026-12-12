#!/bin/bash
# One resumable round of the text route for market reports. Stages leave marker files in /tmp/sm/mkt_ft/round/.
# SM_REMOTE: the ssh target of the GPU machine that serves the models (user@host). SM_REPO: this repository's path.
B=${SM_REMOTE:?set SM_REMOTE to the ssh target of the GPU machine}; R=${SM_REPO:-$(cd "$(dirname "$0")/../.." && pwd)}; W=/tmp/sm/mkt_ft; M=$W/round; mkdir -p $M
sshb() { timeout "${T:-60}" ssh -o BatchMode=yes -o ConnectTimeout=15 $B "$@"; }
say() { echo "$(date +%H:%M:%S) $*"; }
until sshb 'echo ok' 2>/dev/null | grep -q ok; do say "no access to blazar yet"; sleep 300; done
if [ ! -f $M/1_ocr ]; then
  until sshb '! pgrep -f "[o]cr_api_new.py mkt/regions_all" >/dev/null'; do say "ocr still running: $(sshb 'find ~/sm/mkt/ocr_all -name "r*.txt" | wc -l')"; sleep 300; done
  rsync -a $B:sm/mkt/ocr_all/ $W/ocr_all/ && touch $M/1_ocr; say "ocr files: $(find $W/ocr_all -name 'r*.txt' | wc -l)"
fi
if [ ! -f $M/2_pairs ]; then
  cd $R && python3 scripts/smallmodel/market_make_text_ft.py $W/train.jsonl $W/train_more.jsonl --ocr $W/ocr_all --titles /tmp/qs/tasks/sources/titles/ca_titles.json --out $W/text_train.jsonl && touch $M/2_pairs
fi
if [ ! -f $M/3_trained ]; then
  rsync -a $W/text_train.jsonl $R/scripts/smallmodel/ft_text.py $B:sm/mkt/
  if ! sshb 'pgrep -f "[f]t_text.py" >/dev/null || grep -a -q "^saved" ~/sm/ft_qwen4b_market_v1.log 2>/dev/null'; then
    T=120 sshb 'bash -s' <<'EOF'
cd ~/sm; pkill -f "[p]ort 8101"; pkill -f "[p]ort 8106"; sleep 10; free -g | sed -n 2p
if pgrep -f "[v]llm serve|[s]glang|[f]t_train" >/dev/null; then echo "other GPU jobs of mine still running; not starting"; exit 1; fi
nohup venv/bin/python mkt/ft_text.py mkt/text_train.jsonl ft_qwen4b_market_v1 --model Qwen/Qwen3.5-4B --epochs 2 --lr 1e-5 --accum 4 --mem-frac 0.5 > ft_qwen4b_market_v1.log 2>&1 &
sleep 5; echo started
EOF
  fi
  until sshb 'grep -a -q "^saved" ~/sm/ft_qwen4b_market_v1.log || ! pgrep -f "[f]t_text.py" >/dev/null'; do say "training: $(sshb 'grep -a "^step\|OOM\|Error" ~/sm/ft_qwen4b_market_v1.log | tail -1 | cut -c1-90')"; sleep 600; done
  sshb 'grep -a -q "^saved" ~/sm/ft_qwen4b_market_v1.log' && touch $M/3_trained || { say "training did not save: $(sshb 'tail -c 400 ~/sm/ft_qwen4b_market_v1.log')"; exit 1; }
fi
if [ ! -f $M/4_scored ]; then
  T=200 sshb 'bash -s' <<'EOF'
cd ~/sm; pgrep -f "[p]ort 8107" >/dev/null || { export CUDA_HOME=/usr/local/cuda-13.0 PATH=/usr/local/cuda-13.0/bin:$HOME/sm/venv_vllm/bin:$PATH
nohup venv_vllm/bin/vllm serve $HOME/sm/ft_qwen4b_market_v1 --served-model-name mkt4b --port 8107 --host 127.0.0.1 --gpu-memory-utilization 0.25 --max-model-len 12000 > vllm_mkt4b.log 2>&1 & }
for i in $(seq 1 34); do sleep 5; curl -s -m 2 localhost:8107/v1/models | grep -q mkt4b && break; done; curl -s -m 2 localhost:8107/v1/models | head -c 40; echo; free -g | sed -n 2p
EOF
  pgrep -f "18107:127.0.0.1:8107" >/dev/null || ssh -f -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 18107:127.0.0.1:8107 $B; sleep 2
  cd $R && python3 scripts/smallmodel/market_structure.py /tmp/sm/market_big/eval_regions /tmp/sm/market_big/ocr/glm /tmp/sm/market_big/out/ft_text_v1 --model mkt4b --url http://127.0.0.1:18107/v1 \
      --titles /tmp/qs/tasks/sources/titles/ca_titles.json --prompt-file scripts/smallmodel/market_ft_text_prompt.md --max-tokens 3500 --workers 16 | tail -1
  python3 scripts/smallmodel/market_score.py /tmp/qs/results/market_local /tmp/sm/market_big/out/ft_text_v1 | tail -1 && touch $M/4_scored
fi
say "round finished"
