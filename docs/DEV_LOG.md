# 개발 기록

## 2026-12-01 — 초기 환경 구축 및 연구 계획

- 저장소가 `main` 브랜치이며 작업 트리가 깨끗한 것을 확인했다.
- Python 3.14.2와 실행 파일 경로를 확인했다. 시스템 인터프리터를 사용 중이며 저장소 전용 가상환경은 활성화되어 있지 않다.
- `develop` 브랜치를 생성하고 해당 브랜치로 전환했다.
- `src/`, `tests/`, `experiments/`, `data/`, `results/`, `figures/`, `docs/` 디렉터리 골격을 만들었다.
- README, 연구 계획 및 AI 활용 기록을 작성했다.
- 기존 `.gitignore`의 Python 캐시, 가상환경, 테스트·분석 도구 관련 제외 규칙을 확인하고 운영체제 메타데이터 제외 규칙을 추가했다.
- 연구 계획을 검토·구체화해 모든 일치 위치(겹치는 일치 포함)를 반환하는 공통 문제 정의, 입력 길이 및 유형, 20회 반복 측정, 시간/비교 계측 분리, 전처리/검색 시간 분리, 요약 통계와 재현성 기록 항목을 명시했다.
- 알고리즘을 구현하지 않았고 테스트나 성능 실험을 실행하지 않았다. 실험 결과를 생성하거나 기록하지 않았다.

## 2026-12-02 — Naive Search 구현 및 검증

- 깨끗한 `develop`에서 `feature/02-naive-search` 브랜치를 생성했다.
- `tests/test_naive.py`에 경계 조건, 겹치는/여러 일치, 한글·유니코드 및 비교 횟수 검증을 먼저 작성했다. 구현 전 `python3 -m unittest discover -s tests -v`가 `src.naive` 모듈 부재로 실패하는 RED 결과를 확인했다.
- `src/naive.py`에 Naive Search 일반 함수와 문자 비교 횟수 계측 함수를 구현했다. 두 함수는 같은 위치를 반환하며, 일반 함수는 비교 횟수를 세지 않는다.
- 이론 기대 비교 횟수 `9`, `5`, `12`, `0`을 테스트에 명시했다. 최악 비교 상한, 복잡도 및 보조 공간과 결과 공간의 구분을 `docs/ALGORITHMS.md`에 기록했다.
- README에 API 호출 및 테스트 명령을 추가했다. KMP와 Boyer-Moore는 구현하지 않았고 성능 측정도 시작하지 않았다.
- 최종 검증 결과: `python3 -m unittest discover -s tests -v`에서 13개 테스트 통과, `git diff --check` 오류 없음. 비교 횟수 테스트 결과는 각각 `9`, `5`, `12`, `0`회다.

## 2026-12-02 — DAY 2 최종 정확성 검증

- `src/naive.py`와 `tests/test_naive.py`를 재검토했다. 일반 검색 함수에는 문자 비교 카운터가 없으며, 계측 함수도 동일한 후보 시작 위치와 왼쪽→오른쪽 문자 비교를 사용한다.
- 테스트에만 문자열 슬라이싱 기준 정답을 추가하고 `A/B` 알파벳의 텍스트 길이 `0–7`, 패턴 길이 `0–4`의 모든 조합을 확인했다. 일반 함수와 계측 함수 모두 기준 정답과 일치했다.
- 전수 검사 입력 쌍은 총 7,905개다. 이 중 `n >= m >= 1`인 모든 검사 사례에서 계측 횟수가 `(n-m+1)m`을 넘지 않음을 확인했다.
- 최종 검증: `python3 -m unittest discover -s tests -v`에서 14개 테스트가 통과했고, 전수 입력 쌍 7,905개를 확인했다. `git diff --check`도 오류 없이 통과했다. 성능 실험은 하지 않았다.

## 2026-12-03 — DAY 3 KMP 구현 및 LPS 검증

- 초기 Git 상태가 깨끗한 `main`이었음을 확인하고 원격을 fetch했다. `develop`은 `origin/develop`과 이미 동기화되어 있어 fast-forward 변경 없이 `feature/03-kmp`를 생성했다.
- 기존 Naive Search 구현·테스트와 README, 연구 계획, 알고리즘 문서, 개발 기록, AI 활용 기록 및 열린 이슈 #3을 확인했다. 기존 Naive Search 코드와 테스트는 수정하지 않았다.
- `tests/test_kmp.py`를 먼저 작성한 뒤 구현 전 실행해 `src.kmp` 모듈 부재로 실패하는 RED를 확인했다.
- `src/kmp.py`에 직접 LPS 계산, LPS 재사용 검색, 일반 KMP 검색, 별도 전처리·검색 비교 계측 API를 추가했다. 일반 검색에는 비교 카운터를 두지 않았고, 모든 일치 위치 및 겹치는 일치, 빈 패턴 계약을 유지했다.
- 기준 LPS 사례와 검색 경계 사례를 추가했다. 전수 검사에서 슬라이싱 정답 및 기존 Naive Search와 `A/B` 입력 7,905쌍의 결과가 모두 일치했다. 접두사·접미사 기준으로 가능한 `A/B` 패턴 길이 `0–8`의 511개 LPS 결과도 확인했다.
- 반복 입력 `A` 40개와 패턴 `A` 15개 뒤 `B`에서 위치 결과는 둘 다 빈 리스트였고, Naive 비교는 400회, KMP는 전처리 29회와 검색 65회(합계 94회)였다. 이는 비교 계측 검증이며 실행시간 벤치마크는 수행하지 않았다.
- README 및 알고리즘 문서에 API, LPS 정의, 불일치·겹치는 매치 처리, 시간·공간 복잡도와 비교 횟수를 기록했다. Boyer-Moore 구현은 시작하지 않았다.
- 최종 검증 결과: `python3 -m unittest discover -s tests -v`에서 21개 테스트 통과, KMP 검색 전수 7,905쌍 및 LPS 전수 511개 패턴 확인. `git diff --check` 오류 없음. 커밋, push, merge 및 이슈 종료는 하지 않았다.
- 최종 커밋 전 재검토에서 일반 KMP 경로에 비교 카운터가 없고, 계측 경로가 같은 비교·fallback·인덱스 이동 흐름에 카운트 증가만 추가함을 확인했다. 전처리 LPS를 네 개 텍스트에 재사용하고 일반·계측 검색 뒤 배열이 유지되는 테스트를 추가했다.
- 반복 입력 `A^n`과 패턴 `A^15B`(길이 16)를 `n = 100, 1,000, 10,000`에서 재측정했다. Naive 비교 수는 각각 1,360, 15,760, 159,760회로 `(n-m+1)m`과 일치했다. KMP 전처리는 각각 29회, 검색은 185, 1,985, 19,985회, 합계는 214, 2,014, 20,014회였다. 전체 비교 감소율은 84.26%, 87.22%, 87.47%였고, KMP 검색 비교는 세 입력에서 `2n-15`로 선형 증가했다. 실행시간은 측정하지 않았다.
- 재검증 후 전체 테스트 22개가 통과했으며 검색 전수 7,905쌍과 LPS 전수 511개 패턴 검증을 유지했다. 이 검증은 비교 횟수 계측과 LPS 재사용 동작을 포함한다.

## 2026-12-04 — DAY 4 Boyer-Moore 구현 및 이동 검증

- 시작 시 `feature/03-kmp` 작업 트리는 깨끗했다. GitHub 이슈 #4의 목표와 완료 조건, README, 연구 계획, 알고리즘 문서, Naive Search/KMP 구현 및 테스트를 확인했다. `origin/develop`을 fetch한 뒤 로컬 `develop`이 원격과 일치함을 확인하고 `feature/04-boyer-moore`를 생성했다.
- `tests/test_boyer_moore.py`를 먼저 추가하고 구현 전에 실행해 `src.boyer_moore` 부재로 실패하는 RED를 확인했다. 기존 Naive Search 및 KMP 코드와 테스트는 수정하지 않았다.
- `src/boyer_moore.py`에 오른쪽부터 비교하는 Bad Character 및 Strong Good Suffix 전처리·검색을 구현했다. 두 후보 중 큰 이동을 적용하며 Both가 기본이다. Bad Character Only에서 Good Suffix 후보는 1, Good Suffix Only에서 Bad Character 후보는 1로 취급한다. 완전 일치 후에는 Bad Character Only가 1, 나머지 모드는 good-suffix border 이동을 적용해 겹치는 일치를 보존한다.
- 불변 전처리 테이블 재사용 API와 별도 계측 API를 추가했다. 계측 결과는 전처리/검색 문자 비교, 적용 이동 횟수, 총 이동 거리와 평균 이동 거리를 구분한다. 일반 검색은 통계를 수집하지 않는다.
- Bad Character 테이블 사례와 규칙별 이동을 검사했다. 독립적인 직접 이동 기준으로 `A/B`의 길이 1–7 패턴 254개에 대한 1,538개 불일치 위치의 Strong Good Suffix 이동과 모든 완전 일치 이동을 검증했다. 검색 전수 검사에서 텍스트 길이 0–7 및 패턴 길이 0–4의 7,905개 입력에 대해 세 모드의 일반/계측 검색이 슬라이싱 정답, Naive Search, KMP와 일치했다. 한글·유니코드, 빈 입력, 긴 패턴, 반복 및 겹침, 전처리 재사용/불변성도 검사했다.
- 대표 입력 비교는 문자 비교 계측이며 실행시간 벤치마크가 아니다. `A^40` / `A^15B`에서 Naive 검색 400회, KMP 전처리 29회·검색 65회, Boyer-Moore 세 모드는 각각 검색 25회와 25회 이동(평균 1.000)이었다. seed 42의 `ABCD` 무작위 `n=200, m=8` 입력에서는 Naive 249회, KMP 9+246회, Boyer-Moore 검색 비교가 Bad Character Only 69회, Good Suffix Only 115회, Both 57회였다. `"ABAB"*20` / `ABABAB`에서는 모두 38개 일치를 반환했으며 Naive 265회, KMP 5+80회, Boyer-Moore 검색 비교는 각각 265, 228, 228회였다. 각 BM 모드의 이동 통계는 알고리즘 문서에 기록했다.
- `README.md`, `docs/ALGORITHMS.md`, `docs/RESEARCH_PLAN.md`를 갱신했다. 이론 설명에는 구현의 `O(m)` 기대 전처리, `O(m)` 보조 공간, Galil Rule 미적용 및 반복 완전 일치에서 가능한 `O(nm)` 최악 검색을 명시했다. 연구 계획에는 규칙 Ablation과 알파벳 크기별 비교 계획을 추가했다.
- 최종 검증: `python3 -m unittest discover -s tests -v`에서 32개 테스트 통과(기존 Naive/KMP 전수 검사 및 KMP LPS 511개 검사 포함), `git diff --check` 오류 없음. 실제 실행시간 벤치마크는 수행하지 않았다. 커밋, push, merge 및 이슈 종료는 하지 않았다.

## 2026-12-04 — DAY 4 최종 검토 및 확장 검증

- `src/boyer_moore.py`와 `tests/test_boyer_moore.py` 전체를 재검토했다. Strong Good Suffix 표의 직접 기준, 양수 이동, 활성 규칙 후보 중 최대 이동, 일반/계측 검색 결과, 재사용 테이블의 불변성 및 중첩 일치를 확인했다. 일반 검색은 비교·이동 카운터를 쓰지 않으며 계측 검색은 같은 오른쪽→왼쪽 비교, 불일치 규칙 및 완전 일치 이동을 사용하고 결과 흐름을 유지한다.
- 기존 `A/B` 검사 7,905쌍과 Good Suffix 254패턴·1,538 불일치 위치·254 완전 일치 이동 검사를 유지했다. 추가 기준 사례 `AAB`에서 Bad Character 후보가 큰 경우(3 대 1)와 Good Suffix 후보가 큰 경우(1 대 3)를 두고 Both가 큰 이동을 적용함을 확인했다.
- `A/B/C` 텍스트 길이 0–6은 1,093개, 패턴 길이 0–4는 121개로 가능한 입력 조합은 **132,253개**다. 독립 슬라이싱 정답과 Naive/KMP 일반·계측, Boyer-Moore 세 모드 일반·계측 결과가 모두 일치했다.
- Ablation 해석상 모드별 완전 일치 이동이 다름을 기록했다. Bad Character Only는 1, Good Suffix Only와 Both는 `good_suffix[0]`을 사용한다. `ABCDABCD` / `ABCD`는 위치는 모두 `[0, 4]`이나 검색 비교가 각각 9회 대 8회로 달랐다. 현재 구현은 세 모드 모두 두 전처리 테이블을 만들므로 비활성 Good Suffix의 전처리 비용도 Bad Character Only의 전처리 포함 실행에 들어간다. 검색 전용 비교와 준비 비용을 분리해 해석하도록 문서화했으며 기존 대표 결과는 수정하지 않았다. 이동 횟수·거리는 마지막 종료 이동까지 포함함을 명시했다.
- Galil Rule 미적용 한계를 `A^1000` 텍스트와 `A^m` 패턴(`m=5,10,50,100`)으로 확인했다. 일치 개수는 각각 996, 991, 951, 901이다. Naive와 각 BM 모드 검색 비교는 각각 이론식 `(1000-m+1)m`과 일치해 4,980, 9,910, 47,550, 90,100회였다. KMP 검색 비교는 모든 크기에서 1,000회였다. 이는 계측 결과이며 실행시간 벤치마크가 아니다.
- 전체 검증에서 `python3 -m unittest discover -s tests -v` 36개 테스트가 통과했다. Boyer-Moore A/B 7,905쌍, A/B/C 132,253쌍, 기존 Naive 검색 7,905쌍, KMP 검색 7,905쌍 및 LPS 511개 결과를 확인했다. 실행시간 벤치마크는 수행하지 않았다.

## 2026-12-05 — DAY 5 경계 사례 및 무작위 정확성 검증

- 시작 시 `feature/04-boyer-moore` 작업 트리가 깨끗했으며, README, 연구 계획, 알고리즘 문서, 개발·AI 활용 기록, 세 알고리즘 구현과 테스트 및 열린 GitHub 이슈 #5를 확인했다. `origin/develop`을 fetch하고 fast-forward 동기화를 확인한 뒤 `feature/05-correctness-validation` 브랜치를 생성했다. 동기화 시 원격 develop은 이미 최신 상태였다.
- 공통 계약을 문서화했다. 세 알고리즘은 코드 포인트 기준 0-based 정렬 위치, 겹치는 일치와 빈 패턴 경계 위치를 반환한다. 일반 검색은 계측을 하지 않으며 KMP/Boyer-Moore 전처리 테이블은 재사용할 수 있다. 기존 공개 API는 변경하지 않았다.
- `tests/test_randomized.py`에서 시드 `42, 123, 2026, 31415, 27182`마다 2,000개씩 총 10,000개 조합을 검사했다. 문자 집합 크기별 500개/시드, 텍스트 길이 0–500, 패턴 길이 0–100(빈 패턴 포함), 실제 존재/부재 각각 5,000개였다. 처음·중간·마지막·무작위 위치와 반복 문자 겹침 입력을 구성하고, 독립 슬라이싱 정답과 각 구현의 일반·계측 API를 비교했다. Boyer-Moore 기본/통제 모드 세 규칙도 검증했다.
- `tests/test_edge_cases.py`에 한글/영문, 숫자·공백·탭·줄바꿈·특수문자, 이모지, 반복 문자, 동일/장문 패턴, 빈 입력, 조합형 유니코드 11개 사례를 추가했다. 인덱스가 Python 코드 포인트 기준이고 정규화하지 않는 점을 기록했다.
- `tests/test_stress.py`는 일반 테스트에서 기본 skip하고 환경 변수로 별도 실행한다. 실제 32개 조건(무작위 12, 반복 완전 일치 4, 마지막 문자 불일치 4, 시작·중간·끝 삽입 12)을 실행했고, 세 알고리즘 일반·계측 및 Boyer-Moore 세 모드의 결과 320개를 겹침을 보존하는 테스트 전용 `find` 기준과 비교해 통과했다. 반복/마지막 불일치 유형은 n=10,000만 실행했으며 더 큰 길이 조건은 미실행으로 기록했다.
- Boyer-Moore에 `experiment_mode="controlled"`를 추가했다. 기본값은 기존 동작을 유지하고 통제 모드만 완전 일치 후 모든 규칙 모드에서 1칸 이동한다. 불일치 이동 규칙과 동일한 불변 전처리 테이블은 유지했다. 기존 이진 7,905 및 삼진 132,253 전수 범위, 고정 무작위 입력 및 반복 입력에서 통제 모드의 정확성을 검증했다.
- 통제 통계 표는 `ABCDABCD` / `ABCD`에서 기본/통제 순으로 Bad Character Only `9/3/5` 대 `9/3/5`, Good Suffix Only `8/2/8` 대 `11/5/5`, Both `8/2/8` 대 `9/3/5` (검색 비교/이동 수/총 거리)였다. 초기 기대값 세 assertion은 (1) 기본 Bad Character 결과를 8회로 잘못 예상, (2) 통제 Good Suffix 결과를 9회로 잘못 예상, (3) Both 통제에서 이동 거리가 이동 횟수와 같다고 잘못 예상해 실패했다. `ABCD`의 border, 마지막 불일치 인덱스, 해당 문자들의 마지막 출현을 사용해 정렬별 `(alignment, comparisons, shift)` trace를 독립 계산하도록 테스트를 보강했다. 계산된 합계와 계측값이 일치했고 알고리즘 결과 오류는 없었다.
- 전체 일반 검증 `python3 -m unittest discover -s tests -v` 결과 40개 테스트 중 39개 통과, 스트레스 테스트 1개 skip. 별도 스트레스 명령으로 1개 테스트(32 입력)가 통과했다. 기존 A/B 7,905, A/B/C 132,253, LPS 511, Good Suffix 254패턴·1,538 불일치 위치 검증도 통과했다. `git diff --check`는 오류 없이 통과했다.
- `docs/VALIDATION.md`와 `results/validation_summary.json`에 실제 수행 범위와 결과를 기록하고 README, 알고리즘·연구 계획 및 이력을 갱신했다. 실행시간/메모리 벤치마크는 하지 않았으며 DAY 6을 시작하지 않았다. 최초 검증 기록 작성 시점에는 아직 커밋, push, merge 및 이슈 종료를 하지 않았다.
- 최종 재검토에서 기본 인자 Boyer-Moore 회귀 테스트와 `docs/ALGORITHMS.md`의 DAY 4 계측 값(반복, seed 42 무작위, 38개 겹침 입력)이 유지됨을 확인했다. 같은 5개 시드로 모든 무작위 입력을 재생성해 텍스트/패턴의 재현성도 검사했다. 총 10,000개 중 존재·부재가 각각 5,000개였고 알파벳 크기 2/4/26/128마다 2,500개였다. 독립 trace를 포함해 전체 단위 테스트를 다시 실행해 40개 중 39개 통과·스트레스 1개 skip, 분리 스트레스 실행은 32개 조합/320개 검색 결과 비교 통과였다. JSON 파싱과 `git diff --check`도 다시 통과했다. 스트레스 미실행 범위는 반복 완전 일치 및 마지막 문자 불일치에서 텍스트 길이 100,000·1,000,000이며 완료로 기록하지 않았다.
- 사용자 추가 요청 후 지정 메시지의 검증 커밋 `05f3ad4`를 만들고 feature 브랜치에 push했다. 같은 커밋을 `develop`과 `main`에 각각 fast-forward merge 및 push했다. 이슈 #5의 실제 네 완료 조건을 확인해 모두 체크한 뒤 닫았다. 실행시간·메모리 측정과 DAY 6은 시작하지 않았다.

## 2026-12-06 — DAY 6 재현 벤치마크 프레임워크 및 파일럿

- 시작 시 `feature/05-correctness-validation`의 HEAD와 `develop`, `origin/develop`이 최종 커밋 `44f06b0`을 가리키는 것을 확인했다. `git fetch origin` 및 `git pull --ff-only origin develop` 후 차이가 없어 `feature/06-benchmark-framework`를 생성했다. GitHub 이슈 #6은 열린 상태였다.
- 기존 README, 연구·알고리즘·검증·개발·AI 문서, 세 알고리즘의 일반/계측 공개 API와 테스트를 검토했다. 기존 알고리즘 구현과 기존 40개 테스트는 삭제·약화하거나 수정하지 않았다.
- `experiments/benchmark.py`에서 Naive, KMP 및 Boyer-Moore Both를 공통 어댑터로 연결하고, Boyer-Moore 규칙별·controlled 모드도 설정으로 선택하게 했다. `perf_counter_ns()`로 전처리, 테이블 재사용 순수 검색, 별도 end-to-end 검색을 측정한다. 시간 경로에는 계측 API를 사용하지 않고, 독립 기준 정답 검증·문자 비교/이동 계측·파일 작업·통계는 타이머 밖에서 수행한다. Naive 전처리 ns는 정의상 0이다. GC 비활성 정책, 고정 시드별 반복 순서, 워밍업 제외, 결과별 실제 알고리즘 순서 기록을 구현했다.
- `experiments/datasets.py`는 재현 가능한 무작위, 반복 완전 일치, 마지막 문자 불일치, 주기 입력을 만들며, 독립 슬라이싱 기준으로 실제 일치 개수와 존재 조건을 검증한다. 보장 미존재와 관찰 미존재를 구분하고 문자 집합 변경 여부 및 추가 문자 사용을 기록한다. 각 case의 시드, 안정적인 식별자와 텍스트·패턴 SHA-256을 `cases.json`에 남긴다.
- `experiments/benchmark_stats.py`는 원본 반복 데이터에서 표본 수, 평균·중앙값·표본 표준편차, 최소·최대, type-7 선형 보간 Q1/Q3, IQR, CV 및 동일 입력·측정 유형의 Naive 중앙값 대비 speedup을 계산한다. 소표본 미정의 값은 CSV 빈 칸이다. 여러 조건의 시드 변동과 동일 입력 반복 변동을 합치지 않는다.
- `configs/pilot.json`의 실제 실행은 UTC `2026-12-06T03:08:29.991810+00:00`부터 시작했다. `n=1,000/10,000`, `m=5/50`, 알파벳 `4/26`, 존재/미존재 조합의 16개 조건 모두에서 Naive/KMP/Boyer-Moore Both를 3회 워밍업 후 20회 측정했다. 데이터 master seed는 42(조건별 실제 seed 42–57), 순서 seed는 2026이었다. 결과는 `results/pilot_20261206T030829Z_06e45d9c/`에 저장했다: `raw.csv` 960행, `counts.csv` 48행, `summary.csv` 144행, `metadata.json`, `cases.json`. 입력, 실제 일치 수, SHA-256 및 모든 계측 검색 결과 일치를 확인했다.
- 대표 조건의 실제 측정 표와 결과 해석 한계는 `docs/BENCHMARK_PROTOCOL.md`에 기록했다. 파일럿은 환경 검증이며 성능 순위·유의성 주장이 아니고, DAY 7 대규모 실험은 시작하지 않았다.
- 최종 일반 `python3 -m unittest discover -s tests -v`는 51개 중 50개 통과, 대규모 스트레스 테스트 1개는 기존 설정대로 skip됐다. 벤치마크 전용 테스트 11개와 `git diff --check`도 통과했다. 검증 범위는 시드 재현, 조건 및 해시, 반복·워밍업 행 수, 순서 재현, 알고리즘 모드 설정, 시간 측정과 계측 분리, 기준 불일치 실패, 통계, 저장 형식 및 raw 재계산 일치를 포함한다.
- 개발 중 무작위 삽입 위치가 데이터 RNG가 아닌 전역 RNG를 참조할 수 있음을 발견해 case별 RNG를 쓰도록 수정했다. 보장/관찰 미존재 생성 경로가 입력 유형을 기록과 다르게 바꿀 가능성도 검토해 주기 입력 보존 및 구조적 미존재의 기록을 보완했다. 전체 테스트 재실행 중 설정 검증에서 삽입 위치 변수가 초기화되기 전에 참조되는 오류를 발견해 초기화 순서를 수정했고, 파일럿 입력 16개를 다시 생성해 모든 조건·해시가 저장된 결과와 일치함을 확인했다. 문서에서 Naive 전처리 speedup의 0 위치를 분자로 바로잡았다.
- 이 작업 종료 시점에 DAY 6 변경과 파일럿 결과는 커밋·push·merge하지 않았고, 이슈 #6도 종료하지 않았다.

### 측정 공정성 후속 검토

- 최초 파일럿 `results/pilot_20261206T030829Z_06e45d9c/`는 보존했고, 파일럿의 `n=10,000`, `m=50`, alphabet 4 미존재 입력을 조사했다. 텍스트는 U+0100–U+0103만 사용하고 패턴 첫 위치에만 텍스트 밖 U+10FFFF를 넣었다. 모든 9,951개 정렬에서 첫 문자가 불일치했으므로 Naive 비교 수 9,951은 구조적으로 유도된 값이며 동일 알파벳의 일반 무작위 부재를 대표하지 않는다. 후속 생성에서는 `random_absent_extra_symbol`로 분리하고, 동일 알파벳 부재는 유한 후보 공간 검사 및 최대 1,000회 표본 시도 후 명시적 실패로 제한했다.
- 타이밍 코드를 검토해 생성, 기준 검증, 계측, 출력 및 I/O가 측정 구간 밖이고 일반 검색 API만 시간 측정에 사용됨을 확인했다. 검색 결과 리스트의 기존 참조가 다음 타이밍 동안 살아 있던 점을 수정했고, 추가 검토에서 순수 검색 전처리 테이블도 별도 end-to-end 실행 동안 불필요하게 살아 있던 점을 발견해 검색 검증 후, 다음 타이머 전에 해제하도록 수정했다. 수정 전후에도 결과 리스트 생성 비용은 각 검색 API 타이머에 포함된다. GC는 기존 상태를 복원하고 예외 복원 및 객체 수명 순서를 테스트했다.
- 기존 파일럿의 48개 조건별 순수 검색 CV/IQR을 원본 `raw.csv` 및 `summary.csv`로 확인했다. CV ≥ 0.20인 조건 15개를 프로토콜에 그대로 기록했으며 이상치를 제거하지 않았다. Codespaces 공유 환경 부하를 변동 원인으로 단정하지 않았다.
- 최초 metadata는 기반 커밋 `44f06b0`과 dirty 상태만 남기고 source/config 해시가 없어 실제 측정 소스를 정확히 식별할 수 없다. 기록을 소급 수정하지 않았다. 후속 파일럿은 실행 커밋, dirty 상태, 측정 소스 6개와 설정의 SHA-256을 기록했고 현재 파일 해시와 일치함을 검증했다.
- 결과를 덮어쓰지 않고 입력 해시가 일치하는 별도 파일럿을 보존했다: 결과 리스트 수정 후 중간 실행 `results/pilot_20261206T032031Z_a2dedd3e/`, 같은 코드의 반복 실행 `results/pilot_20261206T032135Z_709c28ef/`, 결과 리스트와 전처리 테이블 수명을 모두 반영한 최종 공정성 실행 `results/pilot_20261206T032240Z_d4cc49bc/`. 각 실행은 16조건, `raw.csv` 960행, `counts.csv` 48행, `summary.csv` 144행이다. 네 파일럿 전체의 원본에서 summary를 재계산해 일치했고, 16조건의 입력 해시 및 일치 수도 비교했다. 마지막 실행 대표 조건 표는 `docs/BENCHMARK_PROTOCOL.md`에 기록했다.
- 후속 변경 후 벤치마크 전용 테스트 12개가 통과했고 전체 일반 테스트는 52개 중 51개 통과, 기존 스트레스 테스트 1개는 skip됐다. 최초 staged `git diff --check`에서 Python CSV writer의 표준 CRLF 행 끝이 trailing whitespace로 판정되는 것을 발견했다. 기존 결과 파일을 변형하지 않고 `results/**/*.csv`의 CR을 행 종결자로 취급하도록 `.gitattributes`를 추가했으며, staged `git diff --cached --check`가 통과했다. 이슈 #6 완료 조건은 확인 결과 모두 구현·검증됐으나, 아직 커밋·push·merge 및 이슈 종료 전이다. DAY 7 대규모 실험은 시작하지 않았다.

## 2026-12-07 — DAY 7 길이 실험 설정 및 실행

- 시작 Git 상태는 깨끗했고 현재 HEAD, `develop`, `origin/develop` 모두 DAY 6 최종 커밋 `b76240f`였다. 원격 fetch 및 fast-forward 동기화 후 `feature/07-length-experiments`를 생성했다. GitHub 이슈 #7은 열린 상태다.
- `configs/length_experiment.json`에 네 텍스트 길이, 네 패턴 길이, 알파벳 26, 존재/부재, 실제 입력 시드 42/123/2026, 실행 순서 시드 2026, 3 warmup/20 반복을 설정했다. Stage runner는 A–D 한 단계만 실행해 크기별 독립 결과 폴더를 만든다.
- DAY 6의 추가 문자 미존재 문제를 반영해 텍스트/패턴에 같은 알파벳을 쓰고, 각 `(n, seed)`의 동일 텍스트를 모든 길이·존재 케이스에서 공유하도록 생성기를 추가했다. 존재 패턴은 고정 텍스트 부분 문자열로 선택하고, 부재 패턴은 조건부 샘플링 후 독립 슬라이싱 기준으로 확인한다. 생성 시도와 부재 유형을 기록하며 1,000회 실패 시 대체하지 않고 단계 실패 manifest를 남기도록 했다.
- seed별 20회 중앙값 이후 세 입력 seed 통합, 입력에 짝지은 speedup, 조건별 승자 및 seed 간 일치, 불확실 표식, 스케일링과 선택 지도 분석기를 추가했다. README, 연구 계획, 벤치마크 프로토콜 및 `docs/LENGTH_EXPERIMENTS.md`를 갱신했다.
- 사전 검증에서 벤치마크 전용 테스트가 처음 한 번 실패했다. provenance 소스 목록에 stage runner 추가가 기존 테스트의 예상 소스 집합과 달랐으며, 분석기 해시도 포함해 기대값을 갱신했다. 이후 벤치마크 전용 15개 테스트, Python 모듈 compile, stage runner help 및 `git diff --check`가 통과했다.
- 설정·측정 코드는 사전 커밋 `51ff2552ba9b95f3f0897b6edf8153225edc4f63` (`Day 07: Add text and pattern length experiment framework`)으로 고정했다. push하지 않았다. 이 커밋의 `experiments/benchmark.py`, `experiments/datasets.py`, `experiments/benchmark_stats.py`, stage runner와 세 알고리즘의 SHA-256은 네 stage metadata에 기록되어 현재 측정 소스와 일치한다.
- Stage A/B/C/D를 병렬 없이 순차 실행했다. 각 stage 24조건, raw 1,440행, counts 72행, summary 216행을 저장했고 실행시간은 각각 0.53 / 4.84 / 45.23 / 447.95초다. 결과 경로는 `results/length_stage_A/length_stage_A_20261207T015107Z_f9a5c957/`, `results/length_stage_B/length_stage_B_20261207T015122Z_044df917/`, `results/length_stage_C/length_stage_C_20261207T015138Z_664d4d55/`, `results/length_stage_D/length_stage_D_20261207T015258Z_83161770/`다.
- B 결과 확인 때 이전 Stage A 결과 파일 때문에 metadata `working_tree_changed=true`가 된 것을 잘못된 clean-tree 조건으로 assertion했다. 실행 명령에 fail-fast가 없어 C가 이어 실행됐지만 벤치마크들은 순차였고 병렬 측정은 없었다. 이후 D 전에 A–C 원본을 다시 점검해 모두 조건/행 수·알고리즘·입력·계측·커밋·소스 해시가 맞음을 확인했다. dirty 표시는 측정 코드 변경이 아니라 이전 결과 파일 존재와 일치했다.
- 전체 96 입력 조건은 모두 완료했다. 실제 전체 행 수 5,760/288/864는 목표와 일치했다. 20회 반복, 워밍업 제외, 세 직접 시드, 조건 재생성 해시, 동일 텍스트 공유, 동일 알파벳 부재, 존재 여부 및 일치 수, 계측 API 정답, summary 재계산, 환경·소스·설정 해시 검증이 네 stage에서 통과했다. 미실행/생성 실패 조건은 없다. 당시 생성한 분석 snapshot `results/length_analysis_20261207T020409Z_f8316904/`은 중간 결과로 변경 없이 보존했다.
- 최종 데이터 감사에서 네 stage 모두 24조건, 1,440/72/216행으로 확인했고 합계 96조건, 5,760/288/864행을 대조했다. 직접 시드 세 개와 20회 반복, 워밍업 3회 제외, 48개 동일 알파벳 미존재 조건(외부 문자 0, 생성 시도 47조건 1회·1조건 2회), 존재 여부와 match count, 독립 계측 정답, summary 재계산, 텍스트 공유, 설정 SHA-256을 확인했다. `summary.csv` 864행은 독립 계산 결과와 모두 일치했다. 8개 측정 소스 파일의 기록 해시는 모두 `51ff255`에서 읽은 파일 해시와 일치했다. 현재 분석기만 사후 변경됐으며 해당 과거 해시와 최종 분석기 해시를 분리 기록했다.
- 최초 분석 결과에 있던 시드 간 CV 0.628은 표본 표준편차를 중앙값으로 나눈 값이었다. 일반 sample CV의 분모는 산술평균이므로 최댓값을 0.4656으로 정정하고, 분석기에서 각 통합 시간 중앙값 비율과 동일 시드 paired speedup 중앙값을 별도 열로 추가했다. 정확한 순위 동률은 `=`로 묶으며 pairwise 역전은 엄격한 반대 순위만 계산한다. 중간 결과를 덮어쓰지 않고 최초 snapshot, pairwise 분석 snapshot, 최종 감사 snapshot을 각각 보존했다.
- 독립 원본 재계산 및 최종 분석 결과는 `results/length_analysis_20261207T021305Z_7cad6766/`에 저장했다. Boyer-Moore Both는 통합 검색 및 end-to-end 32/32조건의 최저였으나, 검색시간 불확실 조건 1개, 전체시간 불확실 조건 2개를 표시했다. Naive/KMP 비교수-검색시간 pairwise 역전은 20조건 모두 두 알고리즘 사이였고, 동일 입력 반복 CV≥0.20은 90/288그룹이었다. CV 및 해석 기준은 `docs/LENGTH_EXPERIMENTS.md`에 기록했다.
- DAY 7 최종 감사·분석 수정·문서화 과정에서 원본 Stage A–D 데이터를 재실행·수정·덮어쓰지 않았다. 각 stage 당시 dirty 상태는 A clean, B의 A 결과, C의 A/B 결과, D의 A/B/C 결과 디렉터리로 구분 기록했다. 단계의 working-tree dirty 표시는 측정 소스 변경으로 해석하지 않았다.
- 최종 검증 `python3 -m unittest discover -s tests -v`는 58개 중 57개 통과, 기존 장시간 stress test 1개는 기본 설정대로 skip됐다. `python3 -m compileall -q src experiments tests`와 `git diff --check`도 통과했다. stress suite는 별도로 실행하지 않았다.
- DAY 8 반복 문자열/최악 조건 실험은 시작하지 않았다.

## 2026-12-08 — DAY 8 반복 문자열 및 최악 조건 실험

- 시작 시 DAY 7 최종 커밋 `1555861c52e8c331b4bcd73ce4b76500b542b1c0`를 확인했다. `develop`과 `origin/develop`은 해당 커밋을 포함한 동일 상태였다. 열린 GitHub 이슈 #8과 README, 연구 계획, 벤치마크 프로토콜, 알고리즘/검증 문서, DAY 7 결과 및 기존 벤치마크 구현을 확인한 후 `feature/08-repetitive-experiments`에서 작업했다.
- `configs/repetitive_experiment.json`에 48개 main 조건과 별도 14개 BM 규칙 입력을 정의했다. deterministic 반복 완전 일치 `A^n/A^m`, 마지막 문자 불일치 `A^n/A^(m-1)B`, 위상이 같은 `ABAB...` 입력을 설정에서 재현하며 여러 입력 난수 시드로 복제하지 않는다. 단계별 runner와 이론 비교·정답·hash·summary 감사 analyzer를 추가했다.
- 측정 전 설정 및 시간 측정 구현을 사전 커밋 `f6ae4229d5fa94f30d468535fdeafa881532ca68`로 고정했다. Stage A/B/C/D를 병렬로 실행하지 않고 A→B→C→D 일부 순서로 측정했으며, 각 실험에서 워밍업 3회, 시간 반복 20회와 별도 문자 비교 계측을 유지했다. 이 사전 커밋 외에는 최종 커밋을 만들지 않았다.
- Stage A (`n=1,000`) 12조건은 1.853초, Stage B (`n=10,000`)는 18.639초, Stage C (`n=100,000`)는 190.733초에 완료했다. 각 stage 원본은 각각 720 raw / 36 counts / 108 summary 행이다. Stage C 비용에서 Stage D 전체 약 31.8분을 추정하고 실제 짧은 패턴 여섯 조건을 실행한 뒤 비용을 검토했다. Stage D `m=5,10` 6조건은 276.049초, 360 / 18 / 54행으로 완료했다. `m=50,100` 6조건은 미실행으로 남겼으며 결과를 추정치로 대체하지 않았다.
- main 실험 합계는 42/48조건, 2,520 raw, 126 counts, 378 summary 행이다. 별도 BM 규칙 실험은 14개 입력×기본/controlled 3규칙, 시간 1,680행, 계측 84행, summary 252행이다. 각 main 입력 hash와 규칙 모드 간 동일 입력 hash, 모든 알고리즘 정답, 실제 일치 개수, 3회 워밍업 제외, 20회 측정, configuration/source SHA-256을 검증했다. 모든 126개 main 이론 비교 계측에서 오차는 0이다. raw 기반 요약 재계산은 main 378행 및 rule 252행 모두 일치했다.
- 최종 분석은 Stage D 완료/미실행 목록, 환경과 Day 7 provenance, 이론 비교, KMP speedup, BM 이동 계측, 규칙별 기본·controlled 분석과 변동성(CV≥0.20인 search 그룹 37개)을 기록했다. Day 7의 32/32 integrated-condition BM 최속과 달리 Day 8은 42/42에서 KMP 최속이었다. 입력 분포·알파벳·일치 개수가 함께 다르므로 원인을 하나로 확정하지 않았다.
- 측정 후 분석기의 summary 감사가 합쳐진 파일들의 행 순서에 의존한 것을 확인했다. 원본 측정 파일은 고치지 않고 `(case_id, algorithm, timing_type)`으로 매칭하도록 수정했다. analyzer 해시 변경은 분석 후속 수정이며 측정 source provenance는 pre-measurement commit에 기록된 해시와 Git tree로 검증했다. 마지막 테스트 fixture에서 numeric zero truthiness 문제도 CSV 문자열에 맞는 fixture로 정정했다.
- `docs/REPETITIVE_EXPERIMENTS.md`에 연구 목적, 입력 정의, 수식 유도, 환경, stage별 실제 비용, 이론 대 계측, BM 규칙 기본·controlled, DAY 7 비교, 가설 평가, 변동성, 미실행 목록 및 재현 명령을 기록했다. README, 연구 계획, 벤치마크 프로토콜, 알고리즘 및 검증 문서도 갱신했다. AI 활용 기록에 검토 범위를 추가했다.
- DAY 8 결과는 `results/repetitive_stage_A/`, `results/repetitive_stage_B/`, `results/repetitive_stage_C/`, `results/repetitive_stage_D/`, `results/repetitive_bm_rules/`와 `results/repetitive_analysis_20261208T015748Z_c05e471d/`에 별도로 보존했다. 각 stage 폴더의 `raw.csv`, `counts.csv`, `summary.csv`, `metadata.json`, `cases.json`을 유지한다.
- 최종 테스트 fixture 수정 뒤 `python3 -m unittest discover -s tests -v`에서 63개 중 62개 통과, 기존 stress test 1개 skip을 확인했다. `python3 -m compileall -q src experiments tests`, `git diff --check`, `git diff --cached --check` 및 Markdown 상대 링크 검사가 통과했다. DAY 9 실제 데이터/DNA 실험은 시작하지 않았다.
- 최종 반영 전 별도 원본 raw 감사에서 main 378개와 BM rules 252개 summary 행의 평균, 중앙값, 표본 표준편차, Q1/Q3, IQR, CV, speedup을 독립 재계산해 모두 일치시켰다. 모든 실제 시간 그룹에서 iteration 1–20, metadata warmup 3을 확인했다. 측정 커밋의 10개 소스 SHA-256, 설정 SHA-256 및 deterministic main 입력/seeded rule 입력 재생을 대조했다. 주기 입력은 홀수/짝수 `m`의 `N` parity와 BM shift 2를 따로 검토했다. 보고서의 IQR 최대값은 CV≥0.20 그룹 내 최대와 전체 그룹 최대를 구분했고, DAY 7 통합 중앙값 비율과 paired speedup도 별도로 명시했다. GitHub 이슈 #8의 네 완료 기준은 48조건 전체 실행을 요구하지 않음을 본문으로 확인했으며, Stage D 미실행 여섯 조건은 미완료로 유지했다.

## 2026-12-09 — DAY 9 실제 텍스트 및 모의 DNA

- 시작 시 `develop`, `origin/develop` 및 HEAD가 DAY 8 최종 커밋 `0aa06ab`를 가리키고 작업 트리가 깨끗함을 확인했다. 열린 이슈 #9의 완료 조건을 확인하고 `feature/09-real-world-datasets` 브랜치에서 진행했다.
- Project Gutenberg eBook 84 *Frankenstein; or, The Modern Prometheus* UTF-8 원문을 2026-12-09에 내려받아 `data/gutenberg_frankenstein_84.txt`로 보존했다. 원문 SHA-256은 `2b97b7f8aad508649481d8dd4f6b54f9b965ddb3ba634e9151c815f537b49e42`다. `UTF-8-sig` 디코딩, CRLF/CR→LF, Gutenberg 시작/종료 마커 사이 본문 추출, 바깥 공백만 제거해 419,336 코드 포인트를 얻었고 처리 본문 SHA-256은 `3839fa35c116713f811903545470041a86079268307ae9fd3ed4d04c88788bc0`다.
- 세 유형(`gutenberg_english`, seed 42 균등 무작위 `A/C/G/T`, `ACGT` 반복 모의 DNA) × `n=10,000/100,000` × `m=10/50/100` × 존재/미존재의 36조건을 구성했다. 존재 패턴은 해당 텍스트 부분 문자열에서 선택했다. 영문·무작위 DNA 미존재 패턴은 입력 알파벳에서 생성해 독립 슬라이싱 기준으로 확인하고, 주기 DNA 미존재는 `A^m`으로 만들었다. 외부 문자는 사용하지 않았고 DNA 입력은 실제 생물학적 서열이 아닌 모의 데이터다.
- 데이터 로더·측정 설정과 기존 benchmark 연결을 테스트한 뒤 측정 전 커밋 `f9ec82c35046ef35d337a68b8b351d55cb5b6a30`으로 고정했다. 입력 전용 테스트 3개, benchmark 테스트 24개, `compileall`, `git diff --check`가 통과했다. 이후 기존 프로토콜로 순차 실행해 워밍업 3회, 시간 반복 20회 및 실행 순서 seed 2026을 사용했다. 결과는 `results/real_world_datasets/day9_real_world_datasets_20261209T004437Z_6e7795d8/`에 있으며 raw 2,160행, counts 108행, summary 324행이다.
- 단일 원본 감사에서 입력을 설정·원문으로 재생성하고 36개 입력 메타데이터와 text/pattern SHA-256, 원문/처리 본문 해시, 측정 소스 12개 해시를 확인했다. 독립 oracle과 3개 알고리즘의 일반 검색 결과 108개가 모두 같았고, 계측 일치 수, 20회 반복 및 raw에서 재계산한 summary 통계도 일치했다.
- End-to-end 최저 중앙값 승수는 영문 BM Both 12/12, 무작위 DNA BM Both 7/12 및 Naive 5/12, 주기 DNA KMP 6/12 및 BM Both 6/12다. DAY 7/8과의 조건별 차이 및 원인 단정의 한계는 `docs/REAL_WORLD_EXPERIMENTS.md`에 기록했다. 최종 `python3 -m unittest discover -s tests -v`는 67개 중 66개 통과, 기존 stress 테스트 1개 skip으로 완료했다. `python3 -m compileall -q src experiments tests` 및 `git diff --check`도 통과했다. DAY 10은 시작하지 않았다. 측정 전 사전 커밋 외의 최종 커밋, push, merge 및 이슈 종료는 하지 않았다.
## 2026-12-10 — DAY 10 전처리·메모리·재사용·알파벳 분석

- DAY 9 완료 커밋 `c1e618e5b5b1033c417599275e90531734862fe1`과 clean develop/origin 상태를 확인한 뒤 이슈 #10의 완료 조건 및 기존 알고리즘/실험 결과를 검토했다. 브랜치 `feature/10-preprocessing-memory-analysis`에서 전처리, 메모리, 재사용, 통제 알파벳 실험기와 설정·분석·검증 테스트를 구현했다. 기존 Naive/KMP/BM 구현과 DAY 1–9 원본을 변경하지 않았다.
- Stage A–D 실행 전 테스트 80개 중 79개 통과, 기존 장시간 stress 1개 skip, `compileall` 및 diff 검사를 통과했고, 측정 코드 freeze commit `4ec2033223b2f5f1ce0852cba2a5212b1769c217`을 만들었다. 이 사전 커밋 이후 측정 코드는 수정하지 않았다.
- Stage A는 48 patterns, 2,880 raw timing rows, 144 count/summary rows로 완료했다. 미세 시간은 작업 묶음 측정 후 per-call 시간으로 보고했으며 Naive preprocessing은 timer 없이 구조적 0으로 기록했다.
- Stage B는 독립 tracemalloc 실행 1,320회(각 조건 5회), 792 summary rows로 완료했다. 검색 input/oracle은 추적 시작 전 만들고, gc enabled 상태를 보존하며 tracing 종료를 보장했다. Python 할당 추적을 RSS로 과장하지 않았다.
- Stage C는 315 batch-strategy groups·6,300 raw timing rows, 315 count rows, 1,260 summary rows를 완료했고 사전 예산을 넘는 9개 batch는 미실행으로 기록했다. 모든 전략에 동일 패턴 및 순서가 고정된 텍스트 목록을 사용했고 재사용 전략의 최초 전처리 비용을 총 실행시간에 포함했다.
- Stage D 목표 144개 중 138개를 실행해 8,280 raw rows·414 counts·1,242 summaries를 보존했다. alphabet 2, m=10의 미존재 패턴 6개는 각 텍스트의 전 후보를 열거해 불가능함을 입증했다. DAY 7과 일치하는 입력 hash는 역사적 참조로만 사용했으며 기존 시간을 새 결과처럼 사용하지 않았다.
- Codespaces 재시작 후 프로세스/진행상태를 확인하고 이미 완료된 측정은 재실행하지 않았다. 출력 원본을 덮어쓰지 않고 summary·hash·iteration·oracle·테이블 fingerprint·tracemalloc restoration 감사를 수행했다. 분석기와 테스트의 사후 변경은 측정 source와 구별했다.
- 상세 결과와 추정 손익분기점, stage omissions, 원본 경로, 선택 기준 초안은 `docs/PREPROCESSING_MEMORY_EXPERIMENTS.md`에 정리했다. 기존 실험 기록의 한계도 해당 보완 연구와 교차 참조했다. Codespaces 재시작 이후 재실험 없이 원본을 감사했고, 최신 분석 스냅샷 `results/day10_analysis/day10_analysis_20261210T020908Z_0229f840/validation.json`에서 A/B/D validation이 true, C가 사전 예산 미실행을 포함한 complete 상태, `all_stage_data_valid=true`임을 확인했다. 최종 `python3 -m unittest discover -s tests -v`는 80개 중 79개 통과, 기존 stress test 1개 skip이다. `python3 -m compileall -q src experiments tests`, `git diff --check`, `git diff --cached --check`도 통과했다. 최종 측정 후 커밋, push, merge, issue close 및 DAY 11/12 작업은 하지 않았다.

## 2026-12-11 — DAY 11 결과 시각화 및 종합 분석

- 최신 `origin/develop` 커밋 `b5237ef`에서 `feature/11-visualization-analysis` 브랜치를 만들고 열린 이슈 #11의 완료 조건을 확인했다. 저장소 루트의 `day11_visualization.zip`은 추적하지 않은 채 ZIP에 포함된 `figures/day11/`, `experiments/plot_day11.py`, `docs/VISUALIZATION_ANALYSIS.md`만 반영했다.
- 기존 DAY 7–10 결과로 작성된 12개 PNG/SVG 쌍과 입력별 SHA-256 manifest를 확인했다. manifest의 원본 입력 15개 해시는 현재 저장소의 해당 파일과 모두 일치했다. 검토된 자료는 시간·비교 횟수·전처리·메모리와 조건/통계를 표시하고, 적용 가능한 Q1–Q3 또는 seed 범위와 함께 측정 사실·이론·가설 지지 여부·미실행 조건·한계를 구분한다.
- README에 DAY 11 문서 링크와 기존 결과만 읽는 재현 명령을 추가했다. 시각화 스크립트는 실행하지 않았고, 벤치마크 재실행이나 그래프 재생성도 하지 않았다.

## 2026-12-12 — DAY 12 최종 보고서 및 재현성 검토

- `main`과 `develop`이 모두 `055744d`를 가리키는 것을 확인했다. 작성자가 해당 커밋에서 전체 단위 테스트를 직접 실행한 결과는 80개 중 79개 통과, 실패 0개, 기존 stress test 1개 skip이다. 세 알고리즘의 대표 검색 결과는 모두 `[0, 2, 4]`다. 이번 문서 검수에서는 테스트와 벤치마크를 재실행하지 않았다.
- 최종 보고서와 저장소 원본 데이터를 대조한 검수 결과로 시간 측정 33,420행, 메모리 측정 1,320행, 그래프 입력 SHA-256 15개, 이론적 비교 횟수 126개 및 보고서 그래프 12종의 일치를 기록했다. 원본 행·해시를 새로 생성하거나 수정하지 않았다.
- 이슈 #12 완료 조건을 `docs/VISUALIZATION_ANALYSIS.md`, 각 실험 기록, README의 재현 절차와 한계에 대조했다. 보고서는 연구 질문과 복잡도·실측 비교를 다루며, 입력 출처·시드·환경·측정 조건·미실행 범위 및 그래프 재현 절차가 문서화되어 있다. 개인정보가 포함된 최종 보고서 PDF는 공개 저장소에 추가하지 않는다.
- 이슈 #13 제출 준비 점검에서는 코드, 테스트 결과, 실험 문서·원본 데이터·그래프의 저장소 경로를 확인했다. `day11_visualization.zip`은 기존 미추적 상태로 남겨 두며 제출물이나 커밋에 포함하지 않는다. LearnUs 제출은 아직 수행하지 않았으므로 이슈 #13은 열린 상태로 유지한다.
- 알고리즘 구현과 기존 실험 데이터는 변경하지 않았다. 문서 변경을 검토한 뒤 커밋할 예정이며, 이번 단계에서는 커밋하지 않는다.
