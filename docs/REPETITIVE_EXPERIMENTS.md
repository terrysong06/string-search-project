# DAY 8 반복 문자열 및 최악 조건 실험

## 연구 목적과 완료 범위

DAY 8은 결정적인 반복 문자열에서 Naive Search, KMP, Boyer-Moore Both의 검색 비교와 시간을 측정하고, 현재 Boyer-Moore 구현의 이동 규칙별 검색 단계 기여도를 비교한다. 입력 생성, 정답 확인, 타이밍, 비교 계측, 원본 기반 통계와 환경·소스 provenance는 DAY 6–7 프로토콜을 따른다.

본 실험의 전체 목표는 `n=1,000/10,000/100,000/1,000,000`, `m=5/10/50/100`, 세 입력 유형의 48조건이다. 실제로 Stage A–C 36조건과 Stage D의 `m=5,10` 6조건, 총 42조건을 완료했다. 전체 Stage D는 무조건 실행하지 않았다. Stage C의 190.733초를 `n` 10배에 외삽하면 D 전체가 약 1,907초(31.8분)이며, D에서 짧은 두 패턴 길이만 실제로 측정하는 데도 276.049초가 걸렸다. 남은 긴 패턴 여섯 조건은 예상 비용이 큰 관계로 미실행으로 남겼다.

DAY 8 결과는 1개의 deterministic input 조건당 1개 텍스트/패턴 쌍이다. 난수 시드별 반복 입력을 만들지 않는다. Boyer-Moore 규칙 실험의 random 입력은 본 실험과 별개이며, 규칙 비교에 필요한 고정 시드 하나씩을 사용한다.

## 입력의 구체적인 정의

모든 문자열 인덱스는 Python 코드 포인트 기준이며, 입력은 다음과 같이 만든다.

| 유형 | 텍스트 | 패턴 | 실제 겹치는 일치 개수 |
| --- | --- | --- | --- |
| 반복 완전 일치 | `A^n` | `A^m` | `n-m+1` |
| 마지막 문자 불일치 | `A^n` | `A^(m-1)B` | `0` |
| 주기 입력 | `ABABAB...`를 길이 `n`으로 절단 | 같은 위상의 `ABAB...`를 길이 `m`으로 절단 | `ceil((n-m+1)/2)` |

주기 입력은 텍스트와 패턴 모두 `A`에서 시작한다. 가능한 정렬 수를 `N=n-m+1`이라 하면, 시작 위치가 짝수인 `k=ceil(N/2)`개가 일치한다. 홀수 시작의 부분 문자열은 첫 문자부터 `B != A`다. 이번 실험은 모두 짝수 `n`이므로 홀수 `m`에서는 `N`이 짝수여서 `k=N/2`, 짝수 `m`에서는 `N`이 홀수여서 `k=(N+1)/2`다. 예를 들어 `n=1,000`에서 `m=5`는 `N=996,k=498`, `m=10`은 `N=991,k=496`이다. 따라서 개수 식은 `ceil((n-m+1)/2)`이며 홀짝에 따른 차이는 `N`의 홀짝으로 나타난다.

AB 패턴의 완전 일치 후 이동은 두 패턴 길이 parity 모두 2다. `AB...` 패턴의 가장 긴 proper border는 `m-2` 길이이므로 안전 이동 `m-(m-2)=2`다. 현재 BM Both는 짝수 시작 정렬에서 완전 일치한 뒤 홀수 정렬을 건너뛰고 다음 짝수 정렬을 검사한다. 완료 이동 수는 `k`, 종료 이동까지 포함한 총 이동 거리는 `2k`다. Bad Character Only는 완전 일치 후 1칸 이동하므로 다른 동작이다. `n,m`의 설정 범위는 모두 `n>=m>=2`다. 세 입력 유형은 반복 생성기에서 직접 만들므로 `seed=2026`은 공통 설정/케이스 식별 메타데이터일 뿐 입력 난수를 선택하지 않는다.

본 실험 입력 해시는 `cases.json`에 기록한다. 같은 `n`에서 반복 완전 일치와 마지막 불일치의 텍스트 SHA-256은 같고, 모든 패턴 길이에서 같은 입력 유형의 텍스트 해시를 공유한다. 주기 텍스트 역시 패턴 길이마다 동일하다. 각 알고리즘은 해당 케이스의 동일 텍스트·패턴을 사용한다.

## 이론적 문자 비교 횟수 유도

여기서 비교는 검색 중 텍스트 문자와 패턴 문자의 비교만 뜻한다. 전처리 문자 비교는 별도 카운터이며 아래 식에 더하지 않는다.

### 반복 완전 일치

`N=n-m+1`개의 모든 정렬에서 Naive는 길이 `m`을 전부 비교하므로 `Nm`회다. 현재 BM Both는 모든 일치 뒤 `good_suffix[0]=1`로 이동한다. Galil 규칙이 없어서 다음 겹치는 정렬에서 이미 일치한 접두부를 재사용하지 않으므로 역시 `Nm`회다. KMP는 `A^m`의 overlap을 LPS로 보존하면서 텍스트 문자를 한 번씩 소비해 검색 비교가 `n`회다.

### 마지막 문자 불일치

Naive는 각 정렬에서 앞의 `m-1`개 `A`를 비교한 뒤 마지막 `B`와 `A`를 비교해 불일치한다. 따라서 `Nm`회다. KMP는 처음 `m-1`개 문자를 한 번씩 일치시키고, 그 뒤 각 `A`에서 패턴 끝의 `B` 비교가 실패한 뒤 LPS fallback으로 같은 텍스트 문자를 `A`와 다시 비교한다. 현재 검색 루프의 정확한 횟수는

`(m-1) + 2(n-m+1) = 2n-m+1`

이다. BM Both는 오른쪽 끝의 `B`와 텍스트 `A`를 1회 비교한다. 불일치 인덱스는 `m-1`, 패턴에서 `A`의 마지막 위치는 `m-2`이므로 Bad Character 이동은 1이다. 일치한 good-suffix가 없는 경우 Good Suffix 이동도 1이어서 각 정렬을 한 칸 이동한다. 검색 비교는 `N`회다.

### 반복 주기 입력

`k=ceil(N/2)`개의 짝수 정렬은 모두 일치하고, `N-k`개의 홀수 정렬은 Naive의 첫 문자 비교에서 실패한다. 따라서 Naive 검색 비교는 `km+(N-k)`회다. 이 주기·위상에서는 KMP가 각 텍스트 문자를 한 번 비교해 `n`회다. BM Both의 `AB` 반복 패턴은 `m>=2`에서 가장 긴 proper border 길이가 `m-2`이므로 완전 일치 뒤 이동은 2다. 짝수 정렬만 확인하므로 BM 검색 비교는 `km`회, 정렬 이동 횟수는 `k`, 종료 이동까지 포함한 총 이동 거리는 `2k`다.

| 입력 | 알고리즘 | 이론 검색 비교 |
| --- | --- | ---: |
| 반복 완전 일치 | Naive / BM Both | `(n-m+1)m` |
| 반복 완전 일치 | KMP | `n` |
| 마지막 문자 불일치 | Naive | `(n-m+1)m` |
| 마지막 문자 불일치 | KMP | `2n-m+1` |
| 마지막 문자 불일치 | BM Both | `n-m+1` |
| 주기 `AB` | Naive | `km+(N-k)` |
| 주기 `AB` | KMP | `n` |
| 주기 `AB` | BM Both | `km` |

예를 들어 `n=100,000,m=100`이면 반복 완전 일치의 일치 수는 99,901, Naive/BM 검색 비교는 9,990,100, KMP 검색 비교는 100,000이다. 마지막 불일치에서는 일치 수 0, Naive 9,990,100, KMP 199,901, BM Both 99,901이다. 주기 입력에서는 `k=49,951`, Naive 5,045,050, KMP 100,000, BM Both 4,995,100회다.

## 실험 변수, 프로토콜 및 provenance

| 항목 | 본 실험 | BM 규칙 비교 |
| --- | --- | --- |
| 텍스트 길이 | 1,000 / 10,000 / 100,000 / 1,000,000 | 10,000 |
| 패턴 길이 | 5 / 10 / 50 / 100 | 10 / 50 |
| 알고리즘 | Naive / KMP / BM Both | BM Bad Character Only / Good Suffix Only / Both |
| 규칙 실험 모드 | 기본 | 기본과 controlled를 각각 분리 |
| 워밍업 / 측정 | 3회 / 20회 | 3회 / 20회 |
| 실행 순서 seed | 2026 | 2026 |
| 입력 seed | deterministic 생성, 중복 seed 표본 없음 | random present 20261208, random absent 20261209 |

시간은 `perf_counter_ns()`로 전처리, 테이블 재사용 순수 검색, 별도 end-to-end 호출을 각각 잰다. 결과 리스트 생성 비용은 검색시간에 포함한다. 입력 생성·oracle 결과 검증·계측·통계·출력 및 이전 결과 리스트/테이블 해제는 타이머 밖이다. 문자 비교와 BM 이동 계측은 시간 측정과 별도 실행이다. 각 행의 반복은 1–20이며 warmup은 raw CSV에 들어가지 않는다. 요약은 raw CSV의 평균, 중앙값, 표본 표준편차, Q1, Q3, IQR, CV와 Naive 대비 speedup을 DAY 6의 type-7 사분위수 정의로 재계산한다.

환경은 CPython 3.14.2, Linux `6.8.0-1070-azure`, AMD EPYC 7763, 프로세스 affinity 2개 CPU였다. DAY 7 metadata도 같은 Python, Linux, CPU 모델, 논리 CPU 수와 affinity를 기록한다. 공유 Codespaces의 외부 부하는 통제되지 않았다.

측정 전 코드·설정 사전 커밋은 `f6ae4229d5fa94f30d468535fdeafa881532ca68`이며, 측정 결과 metadata의 commit도 이 커밋이다. 설정 파일 SHA-256은 `5213e8bb1b4101c0dc18770fd777573a5349cf32277e874ec8aceed6d80c322f`다. 각 stage에는 그 단계별 canonical configuration SHA-256과 전체 설정 파일 SHA-256이 모두 기록되어 있다. 모든 `cases.json` 입력 SHA-256은 설정에서 다시 생성한 텍스트·패턴 해시와 일치했다. Main 입력은 난수 생성에 시드를 사용하지 않지만 공통 metadata의 `input_seed_policy`는 구형 조건별 증가 정책을 설명한다. 이는 metadata 설명의 일반화 한계이며 실제 deterministic 텍스트·패턴과 해시는 검증했다. 결과마다 10개 측정/provenance 소스 파일 SHA-256이 기록되어 있으며, 다음 값은 그 목록의 실제 측정 내용이다.

| 파일 | SHA-256 |
| --- | --- |
| `experiments/benchmark.py` | `314394417c1f657f64287db4a740eae86724c0ae2469ca58918088f5dc321377` |
| `experiments/datasets.py` | `e47e192e4cbe9c4c194fbdcf0f2281f9b5f525b63ca09e0181c0122600201f59` |
| `experiments/benchmark_stats.py` | `80183192c081d04592c0503ce3b2c07492c5a76c8e9fdfa2e5e6053b37a612db` |
| `experiments/analyze_lengths.py` | `c6907a58d76ff22ec61d2659b9cb40357100602637b18b14387e1a5d994cf0f9` |
| `experiments/analyze_repetitive.py` | `6bca0de8eb30fe67cda188412421b0762b57c5602a4978302b3b11e56b1951e6` |
| `experiments/run_length_stage.py` | `a537c048bfa08c36cbeb1f61a0155c39c66eafb33fe8862aa617cbcc25cd5833` |
| `experiments/run_repetitive_stage.py` | `6c0c9999691ad759f9201a536fa492705d1c3350e257f0b18e1424e88faad434` |
| `src/naive.py` | `db55becbdaa07115f3ee970f8b760cf2d5fde533e2826412da3c745cb2f28f53` |
| `src/kmp.py` | `1a8635bd40cc58bf8097ce30afc6933deda9b178b1d81e7006650ba0dc25dad1` |
| `src/boyer_moore.py` | `ae04ecc5bd53690b71c980b0588338f69b306ba1b549b490c083b1ccd1b58e38` |

측정 후 분석기에서 발견된 문제는 여러 stage의 summary를 연결한 순서와 전체 재계산 결과의 정렬 순서가 달라 행 위치끼리 비교한 것이었다. 원본 raw/summary 결과는 수정하지 않았다. 분석기는 `(case_id, algorithm, timing_type)` key로 재계산 행을 대조하도록 고쳤고, 기존 분석기 SHA는 위 사전 커밋 파일을 Git tree에서 확인해 측정 provenance를 유지했다. 이 사후 분석 수정은 시간 측정 코드를 바꾸지 않았다.

## 단계별 실행과 결과 규모

| Stage | n | 상태 | 소요시간 | 조건 | raw / counts / summary 행 | 결과 |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| A | 1,000 | 완료 | 1.853초 | 12 | 720 / 36 / 108 | [`results/repetitive_stage_A/repetitive_stage_A_20261208T014329Z_94dae5c9/`](../results/repetitive_stage_A/repetitive_stage_A_20261208T014329Z_94dae5c9/) |
| B | 10,000 | 완료 | 18.639초 | 12 | 720 / 36 / 108 | [`results/repetitive_stage_B/repetitive_stage_B_20261208T014401Z_79a69d7e/`](../results/repetitive_stage_B/repetitive_stage_B_20261208T014401Z_79a69d7e/) |
| C | 100,000 | 완료 | 190.733초 | 12 | 720 / 36 / 108 | [`results/repetitive_stage_C/repetitive_stage_C_20261208T014435Z_8579e75d/`](../results/repetitive_stage_C/repetitive_stage_C_20261208T014435Z_8579e75d/) |
| D partial | 1,000,000 | `m=5,10` 완료, `m=50,100` 미실행 | 276.049초 | 6 | 360 / 18 / 54 | [`results/repetitive_stage_D/repetitive_stage_D_partial_m5_m10_20261208T014816Z_1fc46e82/`](../results/repetitive_stage_D/repetitive_stage_D_partial_m5_m10_20261208T014816Z_1fc46e82/) |

본 실험은 총 42조건, 시간 측정 2,520행, 별도 계측 126행, 요약 378행이다. 전체 48조건이면 목표대로 2,880 / 144 / 432행이어야 하며, 미실행 여섯 조건의 결과는 생성하지 않았다. Stage A–C만 보면 사용자가 기대한 36조건·2,160 / 108 / 324행과 일치한다. 14개 BM 규칙 입력은 별도 폴더에 시간 1,680행, 계측 84행, 요약 252행을 저장했다: [`results/repetitive_bm_rules/repetitive_bm_rules_20261208T015327Z_195a8635/`](../results/repetitive_bm_rules/repetitive_bm_rules_20261208T015327Z_195a8635/).

미실행 Stage D 조건은 다음 여섯 개다.

| n | m | 입력 유형 | 상태 및 이유 |
| ---: | ---: | --- | --- |
| 1,000,000 | 50 | 반복 완전 일치 | 미실행; 긴 중첩 결과 및 `(n-m+1)m` 재비교 비용 |
| 1,000,000 | 50 | 마지막 문자 불일치 | 미실행; Naive의 약 1억 비교/검색 |
| 1,000,000 | 50 | AB 주기 | 미실행; 일치 결과와 반복 비교 비용 |
| 1,000,000 | 100 | 반복 완전 일치 | 미실행; Naive/BM 각 약 1억 비교/검색 |
| 1,000,000 | 100 | 마지막 문자 불일치 | 미실행; Naive의 약 1억 비교/검색 |
| 1,000,000 | 100 | AB 주기 | 미실행; 긴 겹침 결과와 비교 비용 |

D 전체를 C의 10배 텍스트 증가에 단순 비례시킨 **사전 예상**은 약 1,907초(31.8분)다. 이는 실제 측정시간이 아니다. 실제 Stage D에서 `m=5,10` 여섯 조건에 걸린 시간은 276.049초였고, 원본 raw의 고정 알고리즘 호출시간 합은 Stage C `m=5,10` 22.731초 대 D 부분 실행 220.909초였다. Stage D의 `m=50,100`를 추가 실행하면 비용이 더 커질 수 있어 남은 여섯 조건을 미실행으로 표시했다. 반복 횟수는 모든 실제 조건에서 20회였고, 실행하지 않은 시간을 대체값으로 기록하지 않았다.

## 이론값 대 실측 비교

분석기는 실제 `cases.json`을 설정에서 재생성하고, independent slicing oracle의 결과와 측정 시 검증된 알고리즘 결과/일치 개수를 교차 확인한다. `theory_comparison.csv`의 126개 메인 계측 행에서 이론 검색 비교 횟수와 실측이 모두 일치했다. 차이는 0행이다. 전처리 비교는 별도 열이며 식에 포함하지 않는다.

| n | m | 입력 | 일치 수 | Naive 검색 비교 | KMP 검색 비교 | BM Both 검색 비교 |
| ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 100,000 | 100 | 반복 완전 일치 | 99,901 | 9,990,100 | 100,000 | 9,990,100 |
| 100,000 | 100 | 마지막 문자 불일치 | 0 | 9,990,100 | 199,901 | 99,901 |
| 100,000 | 100 | AB 주기 | 49,951 | 5,045,050 | 100,000 | 4,995,100 |

이는 검색 비교 카운터 결과이며 실행시간으로부터 역산하지 않았다. `counts.csv`에는 전처리 비교와 검색 비교가 나뉘어 있다. 모든 BM 카운터의 이동 횟수/총 이동 거리는 마지막 종료 이동까지 포함하는 기존 계측 계약을 따른다.

## 검색시간, 전체시간 및 알고리즘 비교

아래는 각 입력 조건의 20회 반복 중앙값이며 시간 단위는 ms다. KMP/BM 전처리 시간은 end-to-end에 포함되고 순수 검색 시간에는 포함되지 않는다. speedup은 같은 케이스에서 Naive 중앙값을 해당 알고리즘 중앙값으로 나눈 값이다.

| n | m | 입력 | 알고리즘 | 검색 중앙값 | end-to-end 중앙값 | 검색 비교 | 전처리 비교 | 일치 수 | Naive 검색 speedup |
| ---: | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 100,000 | 100 | 완전 일치 | Naive | 491.888 | 499.710 | 9,990,100 | 0 | 99,901 | 1.000x |
|  |  |  | KMP | 12.021 | 12.100 | 100,000 | 99 | 99,901 | 40.921x |
|  |  |  | BM Both | 525.767 | 520.690 | 9,990,100 | 99 | 99,901 | 0.936x |
| 100,000 | 100 | 마지막 불일치 | Naive | 502.980 | 475.683 | 9,990,100 | 0 | 0 | 1.000x |
|  |  |  | KMP | 15.406 | 15.367 | 199,901 | 197 | 0 | 32.648x |
|  |  |  | BM Both | 46.324 | 46.495 | 99,901 | 99 | 0 | 10.858x |
| 100,000 | 100 | AB 주기 | Naive | 267.702 | 279.525 | 5,045,050 | 0 | 49,951 | 1.000x |
|  |  |  | KMP | 10.537 | 10.594 | 100,000 | 99 | 49,951 | 25.406x |
|  |  |  | BM Both | 276.534 | 268.785 | 4,995,100 | 99 | 49,951 | 0.968x |

이 관측 행렬의 42/42 조건에서 KMP가 순수 검색 중앙값 최저였고, end-to-end도 KMP가 42/42 최저였다. KMP의 Naive 대비 검색 speedup 범위는 완전 일치 2.320–40.921x, 마지막 불일치 1.742–32.648x, 주기 1.640–25.406x다. 이는 구성된 반복 입력에 한정된 결과이며, 일반 무작위 문자열 전체에서의 승자를 뜻하지 않는다.

BM Both는 완전 일치 14조건 전부에서 Naive보다 느렸고 검색 비교도 Naive와 같았다. 마지막 문자 불일치는 14조건 중 10조건에서 Naive보다 빨랐으며, 검색 비교는 매 정렬당 한 번뿐이었다. AB 주기에서는 14조건 중 BM이 Naive보다 빠른 조건은 없었다. 주기 입력에서 BM은 홀수 정렬을 건너뛰지만 짝수 완전 일치마다 `m`개를 다시 비교하므로 비교 횟수가 `km`이다. Stage D의 완료된 짧은 패턴에서도 같은 양상이 관찰됐다. `n=1,000,000,m=10` 완전 일치에서 BM 646.208ms / Naive 557.759ms, 마지막 불일치에서 BM 444.492ms / Naive 543.823ms, AB 주기에서 BM 327.632ms / Naive 303.832ms였다. 이 세 조건 모두 KMP가 가장 빨랐다.

마지막 문자 불일치에서 BM이 Naive보다 느렸던 나머지 네 조건은 모두 `m=5`였다. 이들에서 BM은 검색 비교를 5배 줄였지만(`N` 대 `5N`), 실제 순수 검색 중앙값은 Naive보다 길었다.

| n | Naive 중앙값 (ms) | BM Both 중앙값 (ms) | Naive 비교 | BM 비교 |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | 0.265 | 0.431 | 4,980 | 996 |
| 10,000 | 2.772 | 4.355 | 49,980 | 9,996 |
| 100,000 | 27.917 | 46.746 | 499,980 | 99,996 |
| 1,000,000 | 281.280 | 442.097 | 4,999,980 | 999,996 |

짧은 패턴에서 비교 감소가 Python 구현의 정렬/규칙 선택 루프 비용을 상쇄하지 못한 결과와 양립하지만, 시간 차이 원인을 비교 수 하나만으로 확정할 수는 없다. 해당 raw 측정값을 유지하며 재측정이나 이상치 제거는 하지 않았다.

반복 완전 일치·주기 입력에서는 결과 리스트가 각각 `k=n-m+1` 또는 약 절반 길이여서 출력 생성 자체가 O(k) 시간 및 공간을 요구한다. 검색 타이머에 리스트 생성은 포함되지만, 별도의 메모리 사용량 측정은 하지 않았다.

## 텍스트 길이·패턴 길이 및 복잡도 해석

고정된 `m`에서 `n`을 늘리면 각 검색 비교식은 `n`에 대한 선형 함수로 보인다. 예컨대 마지막 불일치 BM은 `n-m+1`, 마지막 불일치 KMP는 `2n-m+1`이다. 그러나 고정 `m`의 선형 증가는 Naive 또는 현재 BM Both의 `O(nm)` 최악 복잡도를 부정하지 않는다. `m`도 함께 커지는 반복 완전 일치에서 Naive/BM 비교는 `(n-m+1)m`이고, 주기 입력에서도 매칭되는 비율이 양수여서 Naive/BM은 `Theta(nm)` 비교를 할 수 있다. KMP는 해당 고정 입력 구성에서 검색 `Theta(n)` 비교를 한다.

패턴 길이 증가는 입력 유형별로 다르게 작용한다. 완전 일치의 Naive/BM은 비교 길이 `m`에 직접 비례하고, 마지막 불일치 Naive도 각 정렬에서 `m`회 비교한다. 반대로 마지막 불일치 BM은 항상 1회/정렬이어서 비교 횟수가 `m`에 거의 의존하지 않는다. KMP 마지막 불일치 검색은 `2n-m+1`이며 전처리는 별도 `O(m)`이다. AB 주기 BM은 짝수 정렬을 건너뛰지만 완전 일치마다 패턴 전체를 비교한다. 입력 리스트 크기 `k`가 큰 주기·완전 일치 결과에서는 반환 객체 비용도 시간에 포함되므로 결과 크기와 실행시간을 분리해서 해석한다.

## Boyer-Moore 이동 규칙 비교

규칙 실험은 `n=10,000`, `m=10,50`을 사용했다. 무작위 존재 입력은 난수 seed `20261208`, 무작위 부재 입력은 `20261209`이며 알파벳 크기 4와 26 각각에서 실제 일치/미일치를 독립적으로 확인했다. 무작위 미존재는 외부 문자를 쓰지 않고 동일 알파벳에서 후보를 검증했다. 각 케이스에서 세 규칙 모드와 두 experiment mode가 같은 text/pattern SHA-256을 공유한다. 총 14개 입력 × 6모드 조합, 1,680 raw / 84 counts / 252 summary 행이다.

다음 표는 `m=50`의 대표 케이스다. 시간은 ms, 비교 및 이동 통계는 별도 계측 실행이다. 기본 모드와 controlled 모드의 결과를 섞지 않았다.

| 입력 | 실험 모드 | BM 규칙 | 검색 중앙값 | 검색 비교 | 이동 수 | 총 이동 거리 | 평균 이동 | 일치 수 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| random, alphabet 26, present | 기본 | Bad Character | 0.236 | 492 | 424 | 9,963 | 23.498 | 1 |
|  |  | Good Suffix | 2.026 | 5,064 | 4,808 | 9,951 | 2.070 | 1 |
|  |  | Both | 0.263 | 481 | 414 | 9,963 | 24.065 | 1 |
| random, alphabet 26, absent | 기본 | Bad Character | 0.213 | 407 | 387 | 9,984 | 25.798 | 0 |
|  |  | Good Suffix | 2.379 | 5,783 | 5,566 | 9,951 | 1.788 | 0 |
|  |  | Both | 0.242 | 402 | 384 | 9,984 | 26.000 | 0 |
| 반복 완전 일치 | 기본 | Bad Character / Good Suffix / Both | 26.604 / 26.314 / 26.458 | 497,550 / 497,550 / 497,550 | 9,951 / 9,951 / 9,951 | 9,951 / 9,951 / 9,951 | 1 / 1 / 1 | 9,951 |
| 마지막 문자 불일치 | 기본 | Bad Character / Good Suffix / Both | 3.535 / 2.858 / 4.361 | 9,951 / 9,951 / 9,951 | 9,951 / 9,951 / 9,951 | 9,951 / 9,951 / 9,951 | 1 / 1 / 1 | 0 |
| AB 주기 | 기본 | Bad Character / Good Suffix / Both | 14.689 / 13.130 / 13.282 | 253,775 / 248,800 / 248,800 | 9,951 / 4,976 / 4,976 | 9,951 / 9,952 / 9,952 | 1 / 2 / 2 | 4,976 |

대표 random 입력에서 큰 알파벳과 긴 패턴은 Bad Character가 큰 이동을 유도했다. 이 단일 시드 비교에서 BM Both의 measured comparison은 최소였지만, 모든 random 조건/모드에서 동일한 시간 승자가 된 것은 아니다. 14개 규칙 비교 케이스의 검색시간 최저 모드는 기본 설정에서 Bad Character 6, Good Suffix 5, Both 3조건, controlled에서 각각 5, 6, 3조건이었다. 시간 차이는 표본 반복의 기술적 중앙값이며 유의성 검정은 아니다.

완전 일치 후 이동은 규칙과 입력 구조에 따라 달라진다. `A^50` 패턴에서는 기본 모드 세 규칙 모두 1칸 이동하며 controlled도 1칸이다. 마지막 불일치의 세 규칙은 기본/controlled 모두 매 정렬 1칸 이동한다. `AB...`의 `m=50` 주기 패턴에서는 기본 Bad Character Only가 1칸, Good Suffix Only와 Both가 2칸 이동한다. controlled에서는 모두 1칸으로 통일한다. random 입력은 패턴별 border와 실행 중 완전 일치 여부에 따라 달라지므로 단일 고정 이동값을 적용하지 않는다. 모든 입력별 검색 비교, 이동 수·거리·평균, match count, hash와 검색 중앙값은 `bm_rule_comparison.csv` 84행에 각각 보존했다.

현재 구현은 모든 규칙 모드에서 Bad Character 및 Good Suffix 두 전처리 테이블을 모두 생성한다. 그러므로 이 실험은 두 규칙 중 하나의 전처리를 제거한 비용 비교가 아니라, 공통 전처리를 가진 검색 단계의 규칙 기여도 비교다. 두 테이블의 전처리 비교 수는 `counts.csv`에서 검색 비교와 별도다.

Controlled 모드는 모든 모드의 완전 일치 후 이동을 1로 통일해 불일치 규칙 비교를 통제한다. 아래는 같은 주기 입력에서 두 실험 모드를 각각 비교한 결과다.

| BM 규칙 | 실험 모드 | 검색 중앙값 (ms) | 검색 비교 | 이동 수 | 총 이동 거리 | 평균 이동 | 일치 수 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Bad Character Only | 기본 | 14.689 | 253,775 | 9,951 | 9,951 | 1 | 4,976 |
| Good Suffix Only | 기본 | 13.130 | 248,800 | 4,976 | 9,952 | 2 | 4,976 |
| Both | 기본 | 13.282 | 248,800 | 4,976 | 9,952 | 2 | 4,976 |
| Bad Character Only | controlled | 14.566 | 253,775 | 9,951 | 9,951 | 1 | 4,976 |
| Good Suffix Only | controlled | 14.499 | 253,775 | 9,951 | 9,951 | 1 | 4,976 |
| Both | controlled | 15.159 | 253,775 | 9,951 | 9,951 | 1 | 4,976 |

Controlled는 표준 Boyer-Moore의 일반적인 성능을 대표하지 않으며 기본 모드의 결과를 대체하지 않는다. 기본과 controlled의 전처리 테이블 생성도 동일하다.

## DAY 7 무작위 실험과의 비교

DAY 7 측정 소스 상태는 길이 실험 코드 고정 커밋 `51ff2552ba9b95f3f0897b6edf8153225edc4f63`, DAY 8은 사전 커밋 `f6ae4229d5fa94f30d468535fdeafa881532ca68`다. metadata로 확인한 Python 3.14.2, Linux 플랫폼, AMD EPYC 7763, 2 logical CPU/affinity는 동일하다. DAY 7은 서로 독립적인 직접 입력 시드 42/123/2026의 3개 random 텍스트를 썼고, DAY 8 main experiment는 결정적 반복 문자열만 쓴다. BM 규칙 별도 실험의 random seed는 20261208/20261209다. 입력 유형뿐 아니라 알파벳 분포와 실제 겹치는 일치 개수가 다르므로 성능 차이를 단일 변수의 인과효과로 단정하지 않는다.

다음 표는 같은 `n=10,000,m=50`에서 DAY 7 입력과 DAY 8 입력을 비교한다. DAY 7 수치는 seed별 20회 중앙값을 세 seed에 걸쳐 통합한 값이며 DAY 8은 결정 입력의 20회 반복 중앙값이다. 시간 단위는 ms다.

| 입력/날짜 | 실제 일치 수 | 알고리즘 | 검색 중앙값 | end-to-end 중앙값 | 검색 비교 | BM 평균 이동 | Naive 대비 검색 speedup (통합 중앙값 비율) |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| DAY 7 random present | 1/seed | Naive | 1.515 | 1.511 | 10,423 | — | 1.000x |
|  |  | KMP | 1.565 | 1.558 | 10,411 | — | 0.968x |
|  |  | BM Both | 0.306 | 0.325 | 536 | 21.243 | 4.950x |
| DAY 8 repeated full match | 9,951 | Naive | 23.802 | 23.738 | 497,550 | — | 1.000x |
|  |  | KMP | 1.196 | 1.219 | 10,000 | — | 19.895x |
|  |  | BM Both | 26.433 | 26.432 | 497,550 | 1.000 | 0.900x |
| DAY 7 random absent | 0/seed | Naive | 1.486 | 1.474 | 10,346 | — | 1.000x |
|  |  | KMP | 1.530 | 1.531 | 10,382 | — | 0.971x |
|  |  | BM Both | 0.289 | 0.313 | 477 | 21.683 | 5.147x |
| DAY 8 last-character mismatch | 0 | Naive | 24.266 | 24.397 | 497,550 | — | 1.000x |
|  |  | KMP | 1.539 | 1.549 | 19,951 | — | 15.771x |
|  |  | BM Both | 4.306 | 4.329 | 9,951 | 1.000 | 5.636x |
| DAY 8 AB periodic | 4,976 | Naive | 12.376 | 12.416 | 253,775 | — | 1.000x |
|  |  | KMP | 1.051 | 1.059 | 10,000 | — | 11.777x |
|  |  | BM Both | 13.020 | 12.897 | 248,800 | 2.000 | 0.951x |

DAY 7의 BM은 두 random 조건에서 가장 빨랐고, DAY 8에서는 KMP가 각 반복 입력에서 가장 빨랐다. 마지막 문자 불일치에서 BM은 완전 일치/주기보다 훨씬 유리했지만, 이번 조건에서 KMP보다 빠르지는 않았다. 입력 유형뿐 아니라 알파벳 분포와 실제 일치 개수도 달라 원인을 단일 변수로 확정하지 않는다.

위 DAY 7 표의 speedup은 **세 시드별 중앙값을 먼저 통합한 다음 Naive 통합 중앙값을 알고리즘 통합 중앙값으로 나눈 값**이다. 이는 같은 시드끼리 구한 speedup의 중앙값과 다를 수 있다. 예를 들어 random-present BM 검색은 통합 중앙값 비율 4.950x, paired speedup 중앙값 4.791x이고, random-absent BM은 각각 5.147x, 5.195x다. End-to-end도 random-present BM은 통합 중앙값 비율 4.654x, paired 중앙값 4.476x다. paired 값은 각 seed의 raw에서 20회 중앙값을 구하고 같은 seed의 Naive 중앙값과 나눈 후 세 비율의 중앙값으로 독립 계산했다. 두 정의를 혼용하지 않는다.

DAY 7 분석에서 BM Both가 32/32개 통합 조건의 검색 및 end-to-end 최저였던 반면, DAY 8의 완료 42조건에서는 KMP가 검색 및 end-to-end 모두 42/42 최저였다. 이 순위 반전은 반복 입력에서 Naive/BM의 재비교, KMP의 prefix fallback, 결과 리스트 크기와 입력 분포가 함께 달라진 실제 관측이다. 특정 알고리즘의 우세를 단일 입력 유형 밖으로 일반화하지 않는다. DAY 7의 직접 입력 시드는 42/123/2026의 세 독립 random 텍스트였고 DAY 8 main 입력은 시드별 random 표본 없이 결정적으로 생성했다. 알파벳 분포와 실제 일치 개수도 다르다. 세 seed 통합 중앙값 및 paired 분석의 기반 원자료는 [`day7_comparison.csv`](../results/repetitive_analysis_20261208T015748Z_c05e471d/day7_comparison.csv)와 DAY 7 stage raw 파일이다.

42개 조건에서 각 알고리즘 쌍의 검색 비교 횟수 순위와 검색시간 중앙값 순위를 비교하면 126개 pairwise 비교 중 80개는 같은 방향, 32개는 반대 방향, 14개는 한쪽 또는 양쪽 동률이었다. 따라서 문자 비교 감소가 같은 크기의 시간 이득이나 승자 순위로 항상 이어지지 않는다. 특히 짧은 `m=5` 마지막 불일치에서 BM Both는 Naive보다 비교가 적어도 느렸으며, 반복 완전 일치에서는 Naive/BM의 비교가 동률이어도 시간은 달랐다. 반면 순수 검색시간 최저와 end-to-end 최저 알고리즘은 42조건 모두 일치했다.

## 연구 가설 평가

| 가설 | 평가 | 실제 관측 |
| --- | --- | --- |
| H1: 작은 입력에서 전처리 없는 Naive가 경쟁력을 가질 수 있다 | 부분 지지 | Stage A에서 `n=1,000,m=5` 완전 일치의 Naive는 BM보다 빨랐지만 KMP가 더 빨랐다. 이 반복 입력 표본에서 Naive가 전체 최속은 아니었다. |
| H2: 반복 문자열에서 KMP가 중복 비교를 줄여 효율적일 수 있다 | 지지 | 42/42조건에서 KMP가 가장 빨랐고, 완전 일치/주기에서는 검색 비교가 `n`, 마지막 불일치에서는 `2n-m+1`로 측정됐다. Naive/BM 완전 일치 비교는 `(n-m+1)m`이었다. |
| H3: 무작위 문자열과 긴 패턴에서 BM skip이 유리할 수 있다 | 지지, DAY 7 및 BM 별도 조건에 한정 | DAY 7 random 32조건에서 BM Both가 통합 최속이었고, DAY 8 random alphabet 26/m50의 규칙 실험에서는 평균 이동 23–26, 검색 비교 400–500회대가 관측됐다. 규칙 실험은 BM 모드 간 비교라 Naive/KMP를 포함하지 않으며 random 입력 시드도 조건당 하나다. |

완전 반복과 마지막 불일치는 같은 `"A"*n` 텍스트라도 BM 결과가 반대 방향일 수 있었다. 따라서 반복 문자열 전체에 대한 단일 성능 결론을 내리지 않는다.

## 변동성, 정확성 및 한계

분석 산출물 [`analysis.json`](../results/repetitive_analysis_20261208T015748Z_c05e471d/analysis.json)은 입력 재생성, 소스/config 해시, 계측 결과 검증, 이론 discrepancy, 행 수, stage 소요와 미실행 조건을 기록한다. 실제 최종 snapshot은 [분석 결과 디렉터리](../results/repetitive_analysis_20261208T015748Z_c05e471d/)다. 완료한 main 조건 42개에 대한 독립 정답·계측 일치 및 126개 이론 비교행의 discrepancy 0을 확인했다. 규칙 모드의 모든 입력에서 text/pattern SHA가 6모드 간 같고, 14×6 조합의 계측 결과가 검증됐다.

원본 raw에서 평균, 중앙값, 표본 표준편차, type-7 Q1/Q3, IQR, CV 및 speedup을 별도 Python 계산으로 재산출했다. 모든 main summary 378행과 BM rule summary 252행에서 모든 숫자 필드가 저장 summary와 일치했다. 20개 raw 반복은 그룹마다 iteration 1–20이며 warmup 3회는 raw에 없다. 변동성은 main과 규칙 비교를 따로 계산했다.

| 데이터 | 시간 유형 | 그룹 수 | CV ≥ 0.20 | 최대 CV | 전체 그룹 최대 IQR (ns) | CV≥0.20 그룹 최대 IQR (ns) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Main | search | 126 | 37 | 1.8516 | 37,590,492.25 | 2,082,139.5 |
| Main | end-to-end | 126 | 39 | 0.7145 | 54,040,859.5 | 5,237,998.5 |
| Main | preprocessing | 84 | 46 | 0.6853 | 16,648.75 | 16,648.75 |
| BM rules | search | 84 | 33 | 0.8873 | 3,819,411 | 3,819,411 |
| BM rules | end-to-end | 84 | 35 | 0.8100 | 3,978,258.75 | 3,978,258.75 |
| BM rules | preprocessing | 84 | 62 | 2.3769 | 17,885.5 | 17,885.5 |

Main search의 전체 그룹 최대 IQR은 CV≥0.20 기준에 들지 않은 한 그룹에서 나온다(CV 0.1262). 따라서 CV 기준 최대와 모든 그룹의 최대를 구분한다. 조건별 CV/IQR은 원본 summary에 있고, CV≥0.20 그룹의 목록은 `analysis.json`에 있다. 모든 원본 반복을 보존했으며 outlier 삭제나 선택적 재측정은 하지 않았다. 변동성이 큰 짧은 호출은 환경 영향을 받을 수 있으나 개별 원인을 특정하지 않는다.

GitHub 이슈 #8의 네 완료 조건은 (1) 재생 가능한 반복 입력 정의/조건 기록, (2) 모든 측정 알고리즘의 independent reference 정답 일치, (3) 비교 횟수와 분리 시간의 반복 측정 및 요약 보존, (4) 최악 사례 실측/이론 구분 문서화다. 이슈 본문은 48개 목표 조건 전체의 실행을 완료 조건으로 요구하지 않는다. 따라서 네 기준을 확인해도 Stage D 미실행 6조건을 완료로 표시하지 않으며, 결과 행렬은 42/48로 명시한다.

최종 검증에서 `python3 -m unittest discover -s tests -v`는 63개 테스트 중 62개 통과, 기존 장시간 stress test 1개는 기본 설정대로 skip됐다. `python3 -m compileall -q src experiments tests`, `git diff --check`, `git diff --cached --check`, README 및 docs 상대 Markdown 링크 검사도 통과했다. Stress test는 이 작업에서 별도로 실행하지 않았다.

모든 일치 위치를 반환하는 계약에서 결과 목록 자체의 공간·추가 생성 비용은 `O(k)`이며 `k`는 해당 입력의 일치 개수다. DAY 8 자체에는 별도 메모리 계측이 없었으나 DAY 10에서 반복 완전 일치 등 대표 조건의 결과 유지 메모리와 peak 추가 할당을 별도로 측정했다. 그 tracemalloc 수치는 RSS가 아니며 DAY 8의 raw 결과나 실행시간을 바꾸지 않는다. 현재 BM 구현에는 Galil Rule이 없어 완전 일치/주기 입력의 이미 확인한 겹침을 재사용하지 않는다. 한 개의 플랫폼과 실행 환경, 20회 반복, deterministic main input, BM rule별 단일 fixed seed, 일부 Stage D 미실행은 연구 한계다. 재사용 전략과 출력 리스트 메모리의 상세 결과는 [DAY 10 기록](PREPROCESSING_MEMORY_EXPERIMENTS.md)에 있다. CV/순위는 통계적 유의성 검정이나 다른 하드웨어의 결과가 아니다.

최종 DAY 8 재현 결과는 [`results/repetitive_analysis_20261208T015748Z_c05e471d/`](../results/repetitive_analysis_20261208T015748Z_c05e471d/)의 `theory_comparison.csv`, `repetitive_summary.csv`, `bm_rule_comparison.csv`, `day7_comparison.csv`, `analysis.json`에 있다. 각 stage와 BM 규칙 결과 폴더는 별도 보존하며 raw, counts, summary, metadata, cases를 덮어쓰지 않는다.

## 재현 명령

완료된 입력 정의를 stage별 순차 실행한다. 아래 A–C와 rules 명령은 해당 stage를 실행한다. Stage D 전체 명령은 별도로 실행하지 않는다. 실제 Stage D 부분 실행을 재현하려면 main 설정을 메모리에서 `text_lengths=[1_000_000]`, `pattern_lengths=[5,10]`으로 제한한다.

```sh
python3 -m experiments.run_repetitive_stage --stage A
python3 -m experiments.run_repetitive_stage --stage B
python3 -m experiments.run_repetitive_stage --stage C
python3 - <<'PY'
from pathlib import Path
from experiments.benchmark import run_benchmark
from experiments.run_repetitive_stage import _read_configuration

config_path = Path("configs/repetitive_experiment.json")
config = _read_configuration(config_path)
config["name"] = "repetitive_stage_D_partial_m5_m10"
config["cases"]["text_lengths"] = [1_000_000]
config["cases"]["pattern_lengths"] = [5, 10]
run_benchmark(
    config,
    Path("results/repetitive_stage_D"),
    config_path=config_path,
)
PY
python3 -m experiments.run_repetitive_stage --stage rules
python3 -m experiments.analyze_repetitive \
  --stage-dirs results/repetitive_stage_A/<run-A> \
               results/repetitive_stage_B/<run-B> \
               results/repetitive_stage_C/<run-C> \
               results/repetitive_stage_D/<partial-run-D> \
  --rules-dir results/repetitive_bm_rules/<rules-run> \
  --day7-dirs results/length_stage_A/<day7-A> \
               results/length_stage_B/<day7-B> \
               results/length_stage_C/<day7-C> \
               results/length_stage_D/<day7-D>
```
