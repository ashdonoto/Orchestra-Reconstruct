# Orchestra Reconstruct
**替 AI 生成的音樂找回圖層。** · Edit one musical line without changing the entire track.

[互動工作站 · Interactive demo](https://ashdonoto.github.io/Orchestra-Reconstruct/) · [YouTube Demo](https://www.youtube.com/watch?v=Zw6nSqgre-4) · [AI 協作揭露 · AI disclosure](AI_DISCLOSURE.md)

## 試聽一條旋律 ｜ Try one edit

MIDI 有每個音的時間和音高，但同一條樂器軌可能混合多條旋律。先在挑戰區把整軌換成大提琴，再到工作站只改第一聲部。試著用 Solo 聽七個音，切回合奏，其他 32 音仍然是法國號。你可以下載五軌 MIDI 繼續編曲。

A MIDI track can hold several overlapping lines. Changing its instrument affects all of them. Try selecting individual notes, then switch just P1 to cello and compare A/B. The exported MIDI preserves pitch, velocity and timing. Solo and mute are monitoring controls.

**公開練習曲與影片是不同素材。** 這份新編教學例子不含研究原曲。兩種方法各找出五組，分組內容不同。對照 [Original](examples/Original.mid)、[Greedy](examples/Greedy.mid) 和 [Graph](examples/Graph.mid)。網頁載入預先計算的分組，配器預設為手動指定。

The public exercise is newly written for this release and independent of the video and research datasets. Both methods produce five groups here. Their memberships differ. The page uses precomputed groups, manually specified instrument presets and browser sample playback.

## 方法 ｜ Methods

- **SymphonyGen** 依鋼琴和聲生成管弦伴奏。The upstream generative model supplies orchestral material. It does not run in the browser.
- **Greedy** 逐音選擇成本最低的可接聲部。A local rule appends a note to the cheapest feasible current endpoint or starts a new path.
- **Graph** 將連接節省的成本轉成邊權重，透過最大權匹配組成路徑。Maximum-weight matching considers feasible links across the passage. Both reconstruction methods are rule-based. The cost accounts for pitch leaps, gaps and duration ratios. This baseline excludes overlap, leaps over 12 semitones and gaps over four quarter notes. See [baseline.py](baseline.py).

## 研究結果 ｜ Research evidence

原案例 C 的四小節 39 音由一軌分為 Greedy 六組、Graph 五組。下表是八段合併的 micro F1，單一標註者參考，175 音中 163 音符合計分條件。這些數值不適用於公開練習曲。

The original four-bar C excerpt had 39 notes in one track, six Greedy groups and five Graph groups. These scores pool eight C passages against one annotator, with 163 of 175 notes eligible. Link checks adjacent connections. Pairwise checks shared group membership.

| C · primary micro | Original | Greedy | Graph |
|---|---:|---:|---:|
| Link F1 | 0.5567 | 0.8087 | 0.8530 |
| Pairwise F1 | 0.6535 | 0.6882 | 0.7861 |

反例 B 中，Greedy 找回 36/40 條原軌相鄰連線，Graph 找回 20/40。成本較低仍可能接錯。這些結果衡量分組一致性，無法證明聽感改善。影片中的 BoTW 伴奏與新版全曲研究另計。

In a two-oboe control, Graph recovered 20 of 40 source-track links versus 36 for Greedy despite lower cost. Agreement is not a listening-quality rating. The video accompaniment is separate from ongoing full-piece validation. Aggregate results are supplied for context. Private references are excluded, so the full study cannot be reproduced from this repository.

## 本機執行 ｜ Run locally

Python 3.11 and Node.js 22. Run from the repository root. 網站無需登入、後端或模型權重。

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python demo.py
node build.mjs
python -m http.server 8080 --bind 127.0.0.1 --directory dist
```

開啟 http://127.0.0.1:8080/ 。只看網站可從 node 指令開始。To preview only, start with the Node command. Running demo.py regenerates the three exercise files and web data. [Evaluation functions](evaluation.py) compute agreement between the two solutions as a sanity check, without human ground truth. Push changes to main to rebuild Pages.

### 選用推論 ｜ Optional inference

另用獨立環境和自行獲授權的鋼琴 MIDI。僅提供本專案的推論介接與 MIDI 整理程式。請先確認上游使用條件。Use the [official upstream](https://github.com/symphonygen/symphonygen) at the revision below. Supply your own permitted checkpoint. The upstream source and model are excluded. See the [paper](https://arxiv.org/abs/2604.25498).

```sh
git clone https://github.com/symphonygen/symphonygen.git symphony_gen
git -C symphony_gen checkout 7a4e26f5b83bb7376f906b7f27bb298b3fb6bc94
python3.11 -m venv .inference
.inference/bin/python -m pip install -r symphony_gen/requirements.txt
.inference/bin/python generate_orchestration.py piano.mid --checkpoint model.pt --max-bars 16 -o outputs/demo.mid
```

## 來源與權利 ｜ Credits and rights

蔡禮安 · 國立陽明交通大學。Codex 協助開發、測試與公開版整理。No open-source license is granted here for the research code. Third-party terms remain in force.

- FluidR3_GM by Frank Wen via [MIDI.js Soundfonts](https://github.com/gleitz/midi-js-soundfonts), [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). [Audio credits and changes](site/licenses.txt).
- Instrument Sans, [SIL Open Font License](site/font-license.txt).
