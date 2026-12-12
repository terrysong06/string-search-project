# 문자열 패턴 검색 알고리즘 성능 비교

연세대학교 고급알고리즘 개인 프로젝트입니다. 입력 크기와 문자열 특성에 따라 Naive Search, Knuth-Morris-Pratt (KMP), Boyer-Moore의 성능을 비교하고, 이론적 시간복잡도와 실제 측정 결과의 차이를 분석하는 것을 목표로 합니다.

## 연구 목적

- 텍스트 길이, 패턴 길이, 알파벳 구성, 패턴 출현 여부와 위치에 따른 성능을 비교합니다.
- 실행 시간, 문자 비교 횟수, 전처리 비용, 추가 메모리를 측정합니다.
- 점근적 시간복잡도와 실제 실행 비용이 어떻게 다른지 분석합니다.
- 입력, 실행 조건, 측정 절차와 결과를 기록해 실험을 재현할 수 있게 합니다.

## 비교 알고리즘

- **Naive Search**: 패턴을 텍스트의 각 위치에 맞춰 순차 비교하는 기준 알고리즘
- **KMP**: 접두사/접미사 정보를 이용해 불필요한 재비교를 줄이는 알고리즘
- **Boyer-Moore**: 오른쪽에서 왼쪽으로 비교하며 **Bad Character Rule**과 **Good Suffix Rule**을 모두 적용하는 알고리즘

## 실험 지표

- **검색 실행 시간**: 전처리 시간과 검색 시간을 분리해 측정
- **문자 비교 횟수**: 검색 중 수행한 문자 대 문자 비교 수
- **전처리 비용**: 전처리에 걸린 시간 및 전처리 중 문자 비교 수(해당 시)
- **추가 메모리**: 알고리즘 보조 테이블 등 입력 데이터 외에 사용하는 메모리

## 프로젝트 구조

```text
src/          알고리즘 구현
tests/        정확성 검증
experiments/  성능 비교 실험
data/         실험 입력 데이터
results/      측정 결과
figures/      그래프 및 시각화
docs/         연구 계획 및 개발 기록
```

## 현재 구현

- Naive Search는 `src.naive.naive_search(text, pattern)`으로 호출하며, 모든 일치 시작 인덱스를 오름차순 리스트로 반환합니다.
- 문자 비교 횟수는 별도 함수인 `src.naive.naive_search_with_comparisons(text, pattern)`으로 확인할 수 있습니다. 반환값은 `(인덱스 리스트, 비교 횟수)`입니다.
- 두 함수 모두 겹치는 일치를 포함하고, 빈 패턴에는 `0`부터 `len(text)`까지의 경계 인덱스를 반환합니다. 일반 검색 함수는 비교 횟수를 계측하지 않습니다.
- KMP는 `src.kmp.kmp_search(text, pattern)`으로 호출합니다. LPS 전처리 결과는 `compute_lps(pattern)`으로 계산하며, `kmp_search_with_lps(text, pattern, lps)`에 전달해 재사용할 수 있습니다.
- KMP 문자 비교 계측은 `kmp_search_with_comparisons(text, pattern)`으로 별도 실행합니다. 반환값은 `(인덱스 리스트, 전처리 비교 횟수, 검색 비교 횟수)`이며, 일반 검색 함수에는 계측이 포함되지 않습니다.
- Boyer-Moore는 `src.boyer_moore.boyer_moore_search(text, pattern)`으로 호출하며 Bad Character와 Strong Good Suffix 규칙을 모두 사용하는 것이 기본값입니다. `mode="bad_character_only"`와 `mode="good_suffix_only"`로 규칙별 기여도를 따로 검사할 수도 있습니다. 세 모드 모두 모든 시작 위치와 겹치는 일치를 반환합니다.
- `preprocess_boyer_moore(pattern)`으로 불변 전처리 테이블을 만들어 `boyer_moore_search_with_preprocessing(text, pattern, tables)`에서 여러 텍스트에 재사용할 수 있습니다. 별도 계측 실행인 `boyer_moore_search_with_stats(text, pattern, mode="both")`은 `(위치, 통계)`를 반환하며 전처리/검색 비교 횟수, 이동 횟수, 총 이동 거리와 평균 이동 거리를 구분합니다. 일반 검색 경로는 이 통계를 수집하지 않습니다.
- Boyer-Moore에는 완전 일치 뒤 이동 차이를 통제하는 `experiment_mode="controlled"` 옵션도 있습니다. 이때 세 규칙 모드 모두 일치 후 1칸 이동하며, 불일치 뒤 규칙별 이동은 그대로 유지됩니다. 기존 기본 동작은 `experiment_mode="default"`이며, 통제 실험은 기본 성능 비교를 대체하지 않습니다.
- 세 알고리즘의 일반 함수는 모두 위치 리스트를 반환하지만 계측 API와 전처리 재사용 방식은 다릅니다. Naive는 검색 함수와 비교 계측 함수가 있고 재사용 전처리가 없습니다. KMP는 LPS를 별도로 생성·재사용할 수 있고 계측 API는 전처리·검색 비교 횟수를 따로 반환합니다. Boyer-Moore는 두 불변 테이블을 함께 재사용하며, 계측 API는 비교·이동 통계를 반환합니다. 상세 호출 계약은 [알고리즘 문서](docs/ALGORITHMS.md)를 참고하세요.
- 위치는 Python 문자열의 Unicode 코드 포인트 인덱스입니다. 입력을 정규화하지 않으므로 조합형·분해형 문자는 서로 다른 코드 포인트 시퀀스로 처리됩니다.
- Naive Search, KMP 및 Boyer-Moore의 정확성 검증을 완료하고 DAY 6 벤치마크 파일럿과 DAY 7–10 실험을 수행했습니다. 각 실험의 범위 및 미실행 조건은 해당 실험 기록을 참고하세요.

일반 정확성 테스트와 장시간 스트레스 테스트는 저장소 루트에서 분리해 실행합니다.

```sh
python3 -m unittest discover -s tests -v
STRING_SEARCH_RUN_STRESS=1 python3 -m unittest discover -s tests -p 'test_stress.py' -v
```

첫 번째 명령은 무작위·경계 사례 및 기존 단위 검증을 실행하며 대규모 스트레스 테스트는 건너뜁니다. 두 번째 명령은 기록된 대표 대규모 입력 조건만 실행합니다. 기준 결과와 실제 수행 범위는 [검증 기록](docs/VALIDATION.md)을 참고하세요.

## 벤치마크 파일럿

DAY 6 공정·재현 벤치마크 파일럿은 다음 명령으로 실행합니다.

```sh
python3 -m experiments.benchmark --config configs/pilot.json
```

매 실행은 `results/`에 고유한 새 결과 디렉터리를 만들며, 기존 원본을 덮어쓰지 않습니다. 실행 직후 디렉터리와 대표 조건의 측정 요약이 출력됩니다. `raw.csv`는 반복별 ns 측정과 실행 순서, `counts.csv`는 별도 문자 비교·이동 계측, `summary.csv`는 원본 기반 통계, `metadata.json`은 실행 환경·설정, `cases.json`은 입력 조건·시드·SHA-256을 담습니다.

DAY 6 초기 파일럿(16개 조건, 시간 960행, 계측 48행)은 [`results/pilot_20261206T030829Z_06e45d9c/`](results/pilot_20261206T030829Z_06e45d9c/)에 보존되어 있습니다. 측정 구간의 결과 리스트 수명 수정 후 두 중간 실행은 [`results/pilot_20261206T032031Z_a2dedd3e/`](results/pilot_20261206T032031Z_a2dedd3e/) 및 [`results/pilot_20261206T032135Z_709c28ef/`](results/pilot_20261206T032135Z_709c28ef/)에, 결과 리스트와 전처리 테이블 모두를 타이머 전에 해제하는 최종 공정성 실행은 [`results/pilot_20261206T032240Z_d4cc49bc/`](results/pilot_20261206T032240Z_d4cc49bc/)에 있습니다. 네 실행은 각각 보존하며 결과를 합치지 않습니다. 최초 파일럿의 dirty working tree 소스는 해시로 식별할 수 없어 해당 기반 커밋만으로 정확히 재현할 수 없습니다. 수정 코드 파일럿부터는 측정 소스와 설정 파일의 SHA-256을 기록합니다. 모든 파일럿은 측정 절차 검증용이며 최종 성능 결과가 아닙니다. 입력 분류, 미존재 조건의 구성, 측정 수명 관리, CV/IQR 분석과 재현 한계는 [벤치마크 프로토콜](docs/BENCHMARK_PROTOCOL.md)을 참고하세요.

## DAY 7 길이 실험

DAY 7 실험은 알파벳 크기 26에서 텍스트 길이 `1,000/10,000/100,000/1,000,000`, 패턴 길이 `5/10/50/100`, 실제 존재/동일 알파벳 내 미존재, 직접 입력 시드 `42/123/2026`의 96조건을 모두 완료했습니다. 4개 stage는 순차 실행했고 stage별 결과를 별도 디렉터리에 보존했습니다. 전체 `raw.csv` 5,760행, `counts.csv` 288행, `summary.csv` 864행입니다. 최종 원본 감사·시드 통합·변동성 분석은 [`results/length_analysis_20261207T021305Z_7cad6766/`](results/length_analysis_20261207T021305Z_7cad6766/)에 보존했습니다. 대표 결과에서 BM Both가 32개 조건의 seed 통합 검색시간 및 end-to-end 최저였으나, 짧은 조건과 seed별 순위 변동은 [실험 기록](docs/LENGTH_EXPERIMENTS.md)에서 별도로 해석합니다.

```sh
python3 -m experiments.run_length_stage --stage A
python3 -m experiments.run_length_stage --stage B
python3 -m experiments.run_length_stage --stage C
python3 -m experiments.run_length_stage --stage D
python3 -m experiments.analyze_lengths results/length_stage_A/length_stage_A_* results/length_stage_B/length_stage_B_* results/length_stage_C/length_stage_C_* results/length_stage_D/length_stage_D_*
```

실행 시에는 앞 stage의 파일과 시간·행 수를 확인한 뒤 다음 stage로 진행합니다. 존재 패턴은 고정 시드 텍스트의 부분 문자열에서 선택하고, 부재 패턴은 같은 26문자 알파벳에서 조건부 추출해 독립 슬라이싱 기준으로 확인합니다. 두 존재 조건, 모든 패턴 길이와 세 알고리즘이 같은 `(n, seed)` 텍스트를 공유하며 텍스트는 삽입 등으로 변경하지 않습니다. 재현 명령, 결과 디렉터리와 분석 제한은 [DAY 7 길이 실험 기록](docs/LENGTH_EXPERIMENTS.md)에 있습니다.

## DAY 8 반복 문자열 및 최악 조건 실험

DAY 8은 `A^n/A^m`, 마지막 문자만 다른 패턴, `ABAB...` 주기 입력에서 Naive Search, KMP, Boyer-Moore Both를 비교했습니다. Stage A–C의 36조건과 Stage D의 `m=5,10` 6조건, 총 42/48조건을 실제 완료했습니다. Stage D의 `m=50,100` 여섯 조건은 측정 비용을 검토한 뒤 미실행으로 남겼으며 이론값으로 결과를 대체하지 않았습니다. 완료 실험은 3회 워밍업, 20회 시간 반복, 별도 비교 계측을 사용했고, main 입력은 결정적으로 생성해 시드별 중복 입력을 만들지 않았습니다.

총 2,520개 시간 행, 126개 계측 행, 378개 요약 행을 stage별 원본과 함께 보존했습니다. 별도 Boyer-Moore 규칙 실험은 14개 입력에서 기본/controlled를 분리해 실행했습니다. 이론 대 실측 비교, 실행시간, DAY 7 비교, 한계 및 모든 결과 경로는 [DAY 8 반복 문자열 실험 기록](docs/REPETITIVE_EXPERIMENTS.md)에서 확인할 수 있습니다.

```sh
python3 -m experiments.run_repetitive_stage --stage A
python3 -m experiments.run_repetitive_stage --stage B
python3 -m experiments.run_repetitive_stage --stage C
python3 -m experiments.run_repetitive_stage --stage rules
```

Stage D 전체는 최대 약 1억 비교/검색을 포함하므로 실행 전 비용을 검토해야 합니다. 본 실행에서 완료한 Stage D는 `m=5,10`으로 제한한 부분 실험이며, 재현 설정과 결과는 보고서에 기록되어 있습니다. 측정 코드는 사전 커밋 `f6ae4229d5fa94f30d468535fdeafa881532ca68`에서 고정했습니다. 이후 분석기 감사 수정은 원본 측정을 바꾸지 않았습니다.

## DAY 9 실제 영문 텍스트 및 모의 DNA

Project Gutenberg의 *Frankenstein; or, The Modern Prometheus*와 seed 42의 균등 무작위 DNA, `ACGT` 주기 모의 DNA에서 36조건을 완료했다. 각 조건은 3회 워밍업 후 20회 측정했다. 총 시간 원본 2,160행, 계측 108행, 요약 324행이며, 출처·전처리·SHA-256·주요 결과와 한계는 [DAY 9 실험 기록](docs/REAL_WORLD_EXPERIMENTS.md)에 있다.

```sh
python3 -m experiments.run_real_world_stage \
  --config configs/real_world_experiment.json \
  --output-root results/real_world_datasets
```

측정 결과는 [`results/real_world_datasets/day9_real_world_datasets_20261209T004437Z_6e7795d8/`](results/real_world_datasets/day9_real_world_datasets_20261209T004437Z_6e7795d8/)에 보존되어 있다. 두 DNA 입력은 모의 데이터이며 생물학적 서열이 아니다. 미존재 패턴은 입력 알파벳 안에서 만들고 독립 검색으로 검증했다.

## DAY 10 전처리·메모리·반복 검색 및 알파벳 크기

DAY 10에서는 전처리 비용 48패턴, tracemalloc 메모리 1,320표본, 반복 검색 6,300 batch 행 및 알파벳 크기 통제 실험 138/144 입력 조건을 수행했다. 반복 검색의 사전 예산 초과 9개 batch와 알파벳 2/m=10의 전수 검증된 부재 불가능 조건 6개는 미실행으로 기록했다. 원본 측정, 입력/소스 hash, 재계산 summary, 손익분기 모델 및 모든 한계는 [DAY 10 실험 기록](docs/PREPROCESSING_MEMORY_EXPERIMENTS.md)에서 확인할 수 있다. 기존 Day 7–9의 원본 결과는 별도 보존했다.

측정 코드는 [`4ec2033`](https://github.com/terrysong06/string-search-project/commit/4ec2033223b2f5f1ce0852cba2a5212b1769c217)에서 사전 고정했다. 최신 재검증 결과는 [`results/day10_analysis/day10_analysis_20261210T020908Z_0229f840/`](results/day10_analysis/day10_analysis_20261210T020908Z_0229f840/)에 있다.

```sh
python3 -m experiments.day10 preprocessing
python3 -m experiments.day10 memory
python3 -m experiments.day10 reuse
python3 -m experiments.day10 alphabet --text-length 10000
python3 -m experiments.day10 alphabet --text-length 100000
```

## DAY 11 결과 시각화 및 알고리즘 선택 기준

DAY 7–10의 보존된 결과를 바탕으로 길이·패턴·반복 입력·실제 영문 및 모의 DNA 조건의 검색시간, 비교 횟수, 전처리 비용, 메모리, 재사용 손익분기점을 12개 그래프로 요약했다. 측정 사실과 이론, 탐색적 선택 기준, 미실행 조건 및 해석 한계는 [시각화 및 종합 분석](docs/VISUALIZATION_ANALYSIS.md)에 기록했다. 각 그림의 원본 입력 SHA-256과 지표 설명은 [`figures/day11/manifest.json`](figures/day11/manifest.json)에서 확인할 수 있다. 재현은 기존 측정 결과만 읽으며 벤치마크를 실행하지 않는다.

```sh
python3 -m pip install numpy pandas matplotlib
python3 -m experiments.plot_day11
```

## DAY 12 최종 보고서 및 재현성 검토

최종 검수에서 저장소 원본 시간 측정 33,420행, 메모리 측정 1,320행, 그래프 입력 SHA-256 15개, 이론 비교 126개 및 12개 그래프를 대조했다. 작성자가 커밋 `055744d`에서 실행한 전체 단위 테스트는 80개 중 79개 통과, 실패 0개, 기존 stress test 1개 skip이며 세 알고리즘의 대표 검색 결과는 모두 `[0, 2, 4]`다. 이번 최종 문서 검수에서는 테스트·벤치마크·그래프를 다시 생성하지 않았고, 알고리즘 및 기존 실험 데이터를 수정하지 않았다. 상세 조건과 한계는 [개발 기록](docs/DEV_LOG.md) 및 [시각화·종합 분석](docs/VISUALIZATION_ANALYSIS.md)을 참고한다. 개인정보가 포함된 최종 보고서 PDF는 공개 저장소에 포함하지 않는다.

이슈 #13 제출 준비를 위해 코드, 검증 결과, 보고서 관련 문서, 데이터 및 그림 경로를 확인했다. LearnUs 제출은 아직 완료되지 않았으며, 실제 제출과 제출 시각 기록 전까지 이슈는 열린 상태로 둔다. 저장소 루트의 미추적 `day11_visualization.zip`은 커밋 및 제출물에 포함하지 않는다.

## 실행 계획

1. Naive Search, KMP, Bad Character 및 Good Suffix 규칙을 모두 사용하는 Boyer-Moore를 구현하고 테스트합니다.
2. 텍스트·패턴 길이, 문자 분포, 일치/불일치 여부와 위치를 달리한 입력을 구성합니다.
3. 동일한 입력에서 알고리즘별 실행 시간, 비교 횟수, 전처리 비용 및 추가 메모리를 측정합니다.
4. 측정 조건과 결과를 기록하고 표·그래프로 정리해 이론적 분석과 비교합니다.

실험 착수 시 Python 버전, 운영체제와 하드웨어, 입력 생성 조건 및 난수 시드, 반복 횟수, 측정 도구와 실행 절차를 함께 기록합니다. 현재 확인된 개발 환경은 Python 3.14.2이며, 저장소 전용 가상환경은 아직 설정하지 않았습니다.

## 문서

- [연구 계획](docs/RESEARCH_PLAN.md)
- [개발 기록](docs/DEV_LOG.md)
- [AI 활용 기록](docs/AI_USAGE.md)
- [정확성 검증 기록](docs/VALIDATION.md)
- [벤치마크 프로토콜](docs/BENCHMARK_PROTOCOL.md)
- [DAY 8 반복 문자열 실험](docs/REPETITIVE_EXPERIMENTS.md)
- [DAY 9 실제 텍스트 및 모의 DNA 실험](docs/REAL_WORLD_EXPERIMENTS.md)
- [DAY 10 전처리·메모리·재사용·알파벳 실험](docs/PREPROCESSING_MEMORY_EXPERIMENTS.md)
- [DAY 11 시각화 및 종합 분석](docs/VISUALIZATION_ANALYSIS.md)
