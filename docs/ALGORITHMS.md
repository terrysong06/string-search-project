# 알고리즘 및 공통 인터페이스

## 공통 호출 계약

검색 함수는 `search(text: str, pattern: str) -> list[int]` 형태로 호출하며, 텍스트에서 패턴이 시작되는 모든 인덱스를 0-based 오름차순으로 반환한다. 겹치는 일치도 포함한다. 빈 패턴은 `0`부터 `len(text)`까지 모든 문자열 경계와 일치한다.

일반 검색과 비교 횟수 계측은 별도 함수로 제공한다. 일반 함수는 실행 시간 측정에 계측 비용이 섞이지 않도록 문자 비교 횟수를 세지 않는다. 계측 함수는 `(positions: list[int], comparisons: int)`를 반환한다. 알고리즘별 함수 이름에만 알고리즘을 표시하고 같은 입력 및 반환 계약을 유지한다.

현재 Naive Search 및 KMP의 기본 사용 예시는 다음과 같다.

```python
from src.naive import naive_search, naive_search_with_comparisons
from src.kmp import (
    compute_lps,
    kmp_search,
    kmp_search_with_comparisons,
    kmp_search_with_lps,
)

positions = naive_search("AAAAA", "AAA")  # [0, 1, 2]
positions, comparisons = naive_search_with_comparisons("AAAAA", "AAA")
# ([0, 1, 2], 9)

positions = kmp_search("AAAAA", "AAA")  # [0, 1, 2]
lps = compute_lps("AAA")
positions = kmp_search_with_lps("AAAAA", "AAA", lps)  # [0, 1, 2]
positions, preprocessing_comparisons, search_comparisons = (
    kmp_search_with_comparisons("AAAAA", "AAA")
)
```

Python 문자열 인덱스는 Unicode 코드 포인트 단위다. 이 구현은 정규화하지 않으며, 각 인덱스 위치의 코드 포인트를 직접 비교한다.

### 알고리즘별 호출 및 계측 API

| 알고리즘 | 일반 검색 | 별도 계측 검색 | 전처리 재사용 |
| --- | --- | --- | --- |
| Naive | `naive_search(text, pattern) -> list[int]` | `naive_search_with_comparisons(...) -> (위치, 검색 비교)` | 없음 |
| KMP | `kmp_search(text, pattern) -> list[int]` | `kmp_search_with_comparisons(...) -> (위치, 전처리 비교, 검색 비교)` | `compute_lps` + `kmp_search_with_lps` |
| Boyer-Moore | `boyer_moore_search(text, pattern, mode=...) -> list[int]` | `boyer_moore_search_with_stats(...) -> (위치, 통계)` | `preprocess_boyer_moore` + `boyer_moore_search_with_preprocessing` |

세 일반 검색 API는 모두 정렬된 모든 일치 위치를 반환하며 비교·이동 카운터를 수집하지 않는다. 계측 함수는 일반 함수와 분리되어 있다. KMP의 계측 반환값은 전처리와 검색 비교를 나누며, Boyer-Moore는 비교뿐 아니라 정렬 이동 횟수와 거리를 포함하는 `BoyerMooreStats`를 반환한다. Naive는 전처리 단계가 없다. KMP LPS와 Boyer-Moore 테이블은 여러 검색에서 재사용할 수 있고 검색 과정에서 변경되지 않는다. 따라서 벤치마크에서 세 알고리즘의 일반 검색을 공통으로 호출할 때는 함수 이름을 얇은 호출 어댑터로 맞출 수 있지만, 공개 API 자체를 변경할 필요는 없다.

DAY 6 벤치마크는 이 공개 API를 그대로 사용해 전처리, 테이블 재사용 순수 검색, 별도 end-to-end 검색을 각각 잰다. 시간 측정은 아래 계측 함수와 별도 실행이며, 재현 절차와 결과 필드는 [벤치마크 프로토콜](BENCHMARK_PROTOCOL.md)에 설명한다.

## Naive Search

패턴의 길이를 `m`, 텍스트의 길이를 `n`이라 한다. 가능한 각 시작 위치에 패턴을 정렬한 뒤 왼쪽에서 오른쪽으로 문자를 비교한다. 불일치하면 그 위치의 비교를 멈추고 다음 시작 위치로 이동한다. 패턴이 모두 일치하면 현재 시작 위치를 결과에 추가하고, 다음 위치도 검사하므로 겹치는 일치를 놓치지 않는다.

### 의사코드

```text
if pattern is empty:
    return [0, 1, ..., len(text)]

positions = []
for start from 0 through len(text) - len(pattern):
    offset = 0
    while offset < len(pattern):
        if text[start + offset] != pattern[offset]:
            break
        offset += 1
    if offset == len(pattern):
        append start to positions
return positions
```

### 복잡도

- 최악 문자 비교 횟수: `m > 0`이고 `n >= m`일 때 `(n - m + 1)m`. 가능한 모든 정렬 위치에서 `m`개 문자를 전부 비교하는 경우에 달성된다. 예를 들어 텍스트와 패턴에 반복 문자가 있어 각 정렬 위치에서 마지막 문자만 다르면 이 상한에 도달할 수 있다. `m > n`이면 정렬 위치가 없어 비교는 0회다. 빈 패턴도 비교는 0회다.
- 시간: `n >= m >= 1`일 때 최악 `O(nm)`. `m > n`이면 `O(1)`이며, 빈 패턴은 경계 위치 `n + 1`개 생성에 `O(n)`이 걸린다. 검색 시간에는 결과 리스트에 일치 위치를 추가하는 비용도 포함된다.
- 보조 공간: 결과 리스트를 제외하면 `O(1)`.
- 결과 저장 공간: `k`개 일치 결과에 `O(k)`이며, 빈 패턴은 `k = n + 1`이다.

### 문자 비교 횟수 정의

비교 횟수는 후보 시작 위치에서 수행한 **문자 대 문자 비교 한 번마다 1회** 증가한다. 일치한 비교와 불일치한 비교 모두 포함한다. 불일치 직후 해당 후보 검사를 종료한다. 빈 패턴에는 문자 비교가 없으므로 횟수는 0이다. 인덱스/길이 확인, 결과 저장 및 루프 제어는 문자 비교 횟수에 포함하지 않는다.

확인한 입력별 기대 횟수:

| 텍스트 | 패턴 | 비교 횟수 |
| --- | --- | ---: |
| `AAAAA` | `AAA` | 9 |
| `AAAAA` | `B` | 5 |
| `AAAAAA` | `AAAB` | 12 |
| `ABC` | 빈 문자열 | 0 |

### 전수 정확성 및 비교 상한 검증

`tests/test_naive.py`는 테스트에서만 문자열 슬라이싱으로 기준 위치를 계산한다. 알파벳 `A/B`, 텍스트 길이 `0–7`, 패턴 길이 `0–4`의 모든 조합을 순회해 일반 검색과 비교 계측 검색의 위치가 모두 기준 결과와 같은지 확인한다. 검사한 입력 쌍은 `7,905`개다. 같은 검사에서 `n >= m >= 1`인 모든 쌍에 대해 실제 비교 횟수가 `(n-m+1)m` 이하임도 확인한다.

## Knuth-Morris-Pratt (KMP)

KMP는 패턴 자체에서 반복되는 접두사 정보를 미리 계산해 텍스트의 문자를 불필요하게 다시 비교하지 않는다. 다음 함수로 전처리와 검색을 분리한다.

- `compute_lps(pattern) -> list[int]`: 검색 비교 계측 없이 LPS 테이블을 계산한다.
- `kmp_search_with_lps(text, pattern, lps) -> list[int]`: 전달받은 LPS 테이블로 검색한다. 같은 패턴으로 여러 텍스트를 검색할 때 전처리를 재사용할 수 있다.
- `kmp_search(text, pattern) -> list[int]`: LPS 전처리와 검색을 모두 수행하는 일반 검색 함수. 문자 비교 카운터를 포함하지 않는다.
- `compute_lps_with_comparisons(pattern) -> tuple[list[int], int]`: LPS 테이블과 전처리 중 패턴 문자 비교 횟수를 반환한다.
- `kmp_search_with_lps_and_comparisons(text, pattern, lps) -> tuple[list[int], int]`: 재사용한 LPS로 검색하고 검색 중 문자 비교 횟수를 반환한다.
- `kmp_search_with_comparisons(text, pattern) -> tuple[list[int], int, int]`: 계측 전용 함수. `(위치, 전처리 비교 횟수, 검색 비교 횟수)`를 반환한다.

### LPS 정의와 계산

패턴의 인덱스 `i`에서 `LPS[i]`는 부분 문자열 `pattern[0:i+1]`의 **proper prefix**이자 **suffix**인 문자열 중 가장 긴 것의 길이다. Proper prefix는 부분 문자열 전체와 같지 않은 접두사를 뜻한다. 길이 0의 빈 문자열도 후보이므로 값은 0 이상이며, `LPS[i] <= i`다. 예를 들어 `ABABAC`의 LPS는 `[0, 0, 1, 2, 3, 0]`이다.

계산 중 현재까지 일치한 접두사 길이를 `length`로 유지한다. 다음 문자가 `pattern[length]`와 같으면 `length`를 늘리고 현재 LPS 값으로 저장한다. 다르면 `length`를 `LPS[length - 1]`로 줄여 더 짧은 기존 접두사 후보를 확인하며, `length`가 0일 때까지 일치가 없으면 해당 LPS 값은 0이다. 실패 전까지의 접두사 정보만 재사용하므로 앞서 계산한 문자를 다시 훑지 않는다.

### 불일치와 겹치는 일치 처리

검색은 텍스트 인덱스와 패턴 인덱스를 왼쪽에서 오른쪽으로 진행한다. 문자가 일치하면 둘 다 전진한다. 불일치 시 패턴 인덱스가 0보다 크면 텍스트 인덱스는 그대로 두고 패턴 인덱스를 `LPS[pattern_index - 1]`로 되돌린다. 이는 이미 일치한 접두사 중 가장 긴 proper prefix를 현재 텍스트 위치에 정렬하는 동작이라, 확인된 일치 정보를 버리지 않고 재사용한다. 패턴 인덱스가 0이면 일치 가능한 접두사가 없으므로 텍스트 인덱스만 전진한다.

패턴 전체가 일치하면 시작 위치를 결과에 추가한 뒤 패턴 인덱스를 `LPS[m - 1]`로 설정한다. 이는 방금 일치한 패턴의 가장 긴 proper prefix가 suffix와 겹치는 부분을 다음 후보로 보존하므로, 검색을 재시작하거나 텍스트 문자를 되돌리지 않고도 겹치는 출현을 모두 찾는다. 빈 패턴은 공통 계약에 따라 비교 없이 `0`부터 `n`까지 반환한다.

### 복잡도

텍스트 길이를 `n`, 패턴 길이를 `m`이라 할 때:

- LPS 전처리 시간: `O(m)`. 각 패턴 인덱스는 한 번 전진하고, 불일치 시 LPS를 따라 접두사 후보를 줄인다.
- 순수 검색 시간: `O(n)`. 텍스트 인덱스는 증가 방향으로만 이동하며, 패턴 인덱스의 후퇴는 LPS가 이전 비교 정보를 재사용해 상각 선형 시간에 제한한다.
- 전처리와 검색 전체 시간: `O(n + m)`.
- 보조 공간: LPS 배열에 `O(m)`. 반환 결과 위치 리스트 공간은 제외한다.
- 빈 패턴의 위치 리스트 생성은 `O(n)` 시간, 결과 공간 `O(n)`이다.

### KMP 정확성 및 비교 계측 검증

`tests/test_kmp.py`에서 정형 예시(빈 LPS, 단일 문자, 반복 문자열, 한글 및 유니코드 포함)를 검사한다. 별도의 접두사·접미사 슬라이싱 기준으로 모든 `A/B` 패턴 길이 `0–8`의 `511`개 LPS 결과를 검증했다. 검색은 `tests/test_naive.py`와 동일하게 `A/B` 텍스트 길이 `0–7`, 패턴 길이 `0–4`의 `7,905`개 입력 쌍을 독립 슬라이싱 정답 및 Naive Search와 대조했다. 일반 KMP와 비교 계측 KMP도 모두 같은 결과를 반환한다.

반복 입력은 `text = "A" * n`, `pattern = "A" * 15 + "B"`로 구성했다. 패턴 길이 `m`은 16이며, 모든 입력에서 두 알고리즘의 위치 결과는 빈 리스트였다. Naive Search 비교 수가 `(n - m + 1)m`과 일치하는지 assert로 확인하고, KMP는 전처리 29회 및 검색 `2n - 15`회임을 확인했다. 아래는 실행시간이 아닌 실제 문자 비교 횟수이며, 감소율은 KMP 전체 비교 수를 전처리와 검색 합계로 계산했다.

| 텍스트 길이 `n` | Naive 비교 | KMP 전처리 | KMP 검색 | KMP 전체 | 감소율 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 1,360 | 29 | 185 | 214 | 84.26% |
| 1,000 | 15,760 | 29 | 1,985 | 2,014 | 87.22% |
| 10,000 | 159,760 | 29 | 19,985 | 20,014 | 87.47% |

KMP 검색 비교 수는 `n`이 10배 증가할 때 약 10배 증가하며, 측정값은 `2n - 15`에 해당한다. 전처리 비용은 패턴이 고정되어 29회로 일정하므로 전체 비교 수도 선형으로 증가한다. 이 비교는 카운터와 이론적 증가 양상을 확인하기 위한 것이며, 실행시간 벤치마크가 아니다. 전처리 비교와 검색 비교를 분리해 집계했고, 일반 검색 경로는 비교 횟수를 세지 않는다. LPS 재사용 테스트는 동일 배열로 여러 텍스트를 검색하고 일반·계측 검색 뒤에도 배열 값이 변하지 않는지 확인한다.

## Boyer-Moore

구현은 패턴을 오른쪽에서 왼쪽으로 비교한다. Bad Character와 Strong Good Suffix 전처리 테이블은 `BoyerMoorePreprocessing`에 함께 보관하며, `preprocess_boyer_moore(pattern)`이 반환하는 매핑은 읽기 전용이고 good-suffix 테이블은 튜플이다. 따라서 같은 테이블을 서로 다른 텍스트 검색에 재사용할 수 있고 검색 과정에서 테이블이 바뀌지 않는다. 테이블에는 원래 패턴도 기록되어 있어 다른 패턴과 함께 전달하면 `ValueError`가 발생한다.

```python
from src.boyer_moore import (
    boyer_moore_search,
    boyer_moore_search_with_preprocessing,
    boyer_moore_search_with_stats,
    preprocess_boyer_moore,
)

positions = boyer_moore_search("ABABABACABABAC", "ABABAC")  # [2, 8]
positions = boyer_moore_search(
    "ABABABACABABAC", "ABABAC", mode="good_suffix_only"
)

tables = preprocess_boyer_moore("ABABAC")
positions = boyer_moore_search_with_preprocessing(
    "ABABABACABABAC", "ABABAC", tables
)
positions, stats = boyer_moore_search_with_stats(
    "ABABABACABABAC", "ABABAC", mode="both"
)
# stats.preprocessing_comparisons와 stats.search_comparisons는 별도 값이다.
```

### Bad Character Rule

불일치가 패턴 인덱스 `j`에서 일어나면 텍스트의 불일치 문자가 패턴에 가장 오른쪽으로 나타나는 위치 `r`을 찾는다. `r < j`라면 해당 문자를 `j`와 맞추도록 `j-r`만큼 이동할 수 있다. 패턴에 문자가 없거나 마지막 출현이 `j` 오른쪽이면 양의 이동을 보장하기 위해 최소 1만큼 이동한다. 구현은 각 패턴 문자의 마지막 인덱스를 희소 딕셔너리에 저장한다. 이 규칙은 이미 오른쪽에서 비교해 확인한 패턴 접미부와의 정렬 가능성을 고려하지 않는다.

### Strong Good Suffix Rule

불일치가 인덱스 `j`에서 발생하면 `pattern[j+1:]`은 이미 텍스트와 일치한 접미부다. Strong Good Suffix Rule은 이 접미부의 가장 오른쪽 앞선 출현을 맞추되, 해당 출현의 바로 앞 문자가 불일치 패턴 문자 `pattern[j]`와 다를 때 그 정렬을 사용한다. 앞선 출현이 없으면 일치 접미부의 가장 긴 접미사와 패턴 접두사를 맞춘다. 이 조건은 불일치가 발생한 텍스트 문자를 재검사할 수밖에 없는 정렬을 건너뛰게 한다.

`good_suffix` 테이블은 길이 `m+1`이며, 불일치 인덱스 `j`의 이동은 `good_suffix[j+1]`이다. `good_suffix[0]`은 완전 일치 뒤 이동량으로, 패턴의 가장 긴 proper border(접두사이자 접미사)를 보존해 겹치는 일치를 찾는다. 따라서 Good Suffix Only 및 Both 모드는 일치 후에도 안전한 접두사-접미사 이동을 사용한다. Bad Character Only 모드는 일치 후 1만큼 이동해 겹치는 일치를 보존한다.

### 규칙 선택과 이동

`boyer_moore_search`, `boyer_moore_search_with_preprocessing` 및 계측 API는 다음 `mode`를 지원하며 기본값은 `"both"`다. 아래 일치 후 이동 열은 기본 실험(`experiment_mode="default"`)을 나타낸다.

| 모드 | 불일치 시 이동 | 완전 일치 후 이동 |
| --- | --- | --- |
| `"bad_character_only"` | Bad Character 후보. Good Suffix 후보는 중립값 1 | 1 |
| `"good_suffix_only"` | Strong Good Suffix 후보. Bad Character 후보는 중립값 1 | `good_suffix[0]` |
| `"both"` | 두 후보 중 큰 값 | `good_suffix[0]` |

활성화된 규칙의 안전한 후보 이동 중 큰 값을 선택하며, 어느 경우에도 이동은 최소 1이다. 두 규칙 중 하나를 끈 모드도 해당 규칙의 이동 후보를 1로 취급할 뿐, 정확성을 위한 비교를 생략하거나 결과를 필터링하지 않는다. 모든 모드는 모든 시작 위치를 오름차순으로 반환한다.

완전 일치 후의 이동은 모드 간에 동일하지 않다. Bad Character Only는 1만큼 이동하고, Good Suffix Only와 Both는 `good_suffix[0]`만큼 이동한다. 이 차이는 겹치는 일치를 보존하면서도 다음 정렬 수와 검색 비교 횟수에 영향을 줄 수 있으므로, 세 모드의 비교 횟수 차이를 불일치 규칙만의 순수 효과라고 해석하면 안 된다. 예를 들어 텍스트 `ABCDABCD`, 패턴 `ABCD`는 세 모드 모두 `[0, 4]`를 반환하지만 Bad Character Only는 검색 비교 9회·정렬 이동 3회, 나머지 모드는 검색 비교 8회·이동 2회다. 이 차이는 완전 일치 뒤 Bad Character Only가 1만큼 이동하여 중간 정렬을 한 번 더 검사하는 데서 비롯된다. 기존 대표 입력 결과는 이 정의에 따른 값으로 유지한다.

### 규칙별 통제 실험 모드

`experiment_mode="controlled"`는 기존 `mode`와 별개의 실험 옵션이며, `boyer_moore_search`, 전처리 재사용 검색 및 계측 검색 모두에서 사용할 수 있다. 통제 모드에서는 Bad Character Only, Good Suffix Only, Both 모두 완전 일치 뒤 정확히 1칸 이동한다. 불일치 뒤에는 선택한 규칙(또는 두 규칙 중 큰 안전 이동)을 그대로 적용한다. 기본 모드는 기존과 동일하게 `experiment_mode="default"`이며, 기존 일치 후 이동과 이전 DAY 4 측정 결과를 변경하지 않는다.

세 모드 모두 기존과 똑같이 Bad Character 및 Good Suffix 테이블을 전처리하며, 같은 불변 테이블 객체를 통제 실험의 세 검색에 재사용할 수 있다. 그러므로 전처리 작업량은 고정하고, 완전 일치 뒤 이동 차이의 영향을 제거해 불일치 처리 규칙의 기여도를 비교할 수 있다. 이 통제 실험은 불일치 규칙 간 차이를 분리하기 위한 보조 분석이며, 기본 동작에서 알고리즘이 제공하는 전체 성능 비교를 대체하지 않는다. 두 실험 모드 모두 정확한 모든 일치 위치를 반환해야 한다.

일반 검색은 `boyer_moore_search(text, pattern, mode="both")`이며 통계를 수집하지 않는다. 전처리를 재사용하려면 `preprocess_boyer_moore`와 `boyer_moore_search_with_preprocessing`을 사용한다. 계측은 별도 함수로 분리했다.

- `preprocess_boyer_moore_with_comparisons(pattern)`은 `(테이블, 전처리 중 패턴 문자 비교 횟수)`를 반환한다.
- `boyer_moore_search_with_stats(text, pattern, preprocessing=None, mode="both")`는 `(위치, BoyerMooreStats)`를 반환한다. 전처리 테이블을 제공하지 않으면 그 실행의 전처리 비교와 검색 비교를 나누어 기록한다. 테이블을 재사용하면 이미 수행된 전처리는 이 검색 실행에 포함되지 않으므로 `preprocessing_comparisons`는 0이다. 전처리 횟수를 따로 측정하려면 위의 계측 전처리 함수를 사용한다.
- 세 검색 함수는 `experiment_mode="default" | "controlled"` 키워드 인자를 지원한다. 이는 규칙 `mode`와 독립적이며, 검색 비교 횟수와 이동 통계는 실제 적용한 실험 모드의 값을 기록한다.
- 전처리 비교 횟수는 Strong Good Suffix 테이블 계산에서 수행한 패턴 문자 간 비교만 센다. Bad Character 딕셔너리 구성에는 문자-문자 비교가 없다. 검색 비교 횟수는 검색 중 텍스트 문자와 패턴 문자의 비교만 센다.
- 모든 모드는 선택한 규칙과 관계없이 Bad Character 및 Strong Good Suffix 테이블을 모두 전처리한다. 따라서 일반 검색 전체 경로와 전처리를 포함한 계측 실행에는 비활성화된 규칙의 전처리 비용도 포함된다. 특히 Bad Character Only 계측의 `preprocessing_comparisons`에도 사용하지 않는 Good Suffix 테이블 계산의 패턴 비교가 들어간다. 모드별 순수 검색 비교를 볼 때는 전처리 횟수와 분리하고, 전처리를 재사용하는 경우에는 이미 수행된 전처리 비교를 해당 검색 실행에 중복 합산하지 않는다. 현재 구현은 규칙별 조건부 전처리를 하지 않는다.
- `pattern_shifts`는 각 정렬을 검사한 뒤 적용한 이동 횟수다. 검색을 끝내기 위해 마지막 정렬에서 범위를 벗어나게 적용하는 이동도 포함한다. `total_shift_distance`는 마지막 종료 이동까지 포함한 이동량의 합이고, `average_shift_distance`는 이를 이동 횟수로 나눈 값이다. 따라서 매치가 연속된 `A^n`/`A^m` 입력에서 마지막 매치 뒤 종료 이동까지 이동 횟수에 포함된다. 검사할 정렬이 없으면 이동 관련 값은 모두 0이다.

### 복잡도와 한계

텍스트 길이를 `n`, 패턴 길이를 `m`, 패턴에서 서로 다른 문자의 수를 `d`라 한다.

- Bad Character 전처리는 패턴을 한 번 훑어 마지막 출현을 기록하므로 기대 시간 `O(m)`, 공간 `O(d)` (`d <= m`)이다. 희소 딕셔너리로 표현하므로 전체 Unicode 알파벳 크기에 비례하는 배열을 만들지 않는다.
- Strong Good Suffix 전처리는 border 위치와 이동 배열을 만들고 패턴 경계 정보를 재사용하므로 시간 `O(m)`, 보조 공간 `O(m)`이다.
- 두 전처리를 합친 시간은 기대 `O(m)`, 보조 공간은 `O(m)`이다. 패턴 문자열과 반환 결과 리스트는 별도 입력/출력 공간이다.
- 검색은 오른쪽 비교에서 불일치하면 활성 규칙의 안전한 이동으로 정렬 위치를 건너뛰므로, 문자 분포가 다양하고 패턴이 충분히 길어 이동이 커지는 입력에서 문자 비교 수가 크게 줄 수 있다. 이는 입력 특성에 따른 이점이지 모든 입력에 대한 점근적 보장은 아니다.
- 구현에는 일치한 접미부를 다음 정렬에서 재사용하는 **Galil Rule**이 없다. 따라서 반복 문자의 완전 일치가 겹치는 입력, 예를 들어 텍스트 `A^n`과 패턴 `A^m`에서 각 시작 위치마다 길이 `m`을 다시 비교할 수 있다. 검색 최악 시간은 `O(nm)`이며, 결과 출력 비용도 포함된다. 조건 없이 `O(n+m)` 최악 시간이라고 할 수 없다.
- `m > n`이면 검색 비교와 이동이 0이고, 빈 패턴은 공통 계약에 따라 `n+1`개 경계 위치를 반환하는 데 `O(n)` 시간이 든다.

### 정확성·전처리·대표 비교 검증

Good Suffix 전처리는 테스트 전용 기준에서 모든 `A/B` 패턴 길이 `1–7` (총 254개)과 각 불일치 위치의 이동을 검사한다. 기준은 이미 일치한 접미부의 겹침 제약과 Strong 조건을 각 가능한 양의 이동에 직접 적용해 처음 안전한 이동을 찾는다. 같은 기준으로 완전 일치 후 이동도 검사한다. 각 기준 이동이 양수인지 확인하고, 후보 거리가 다른 사례에서 Both가 두 이동 중 큰 거리를 적용하는지도 검사한다. 검색 전수 검사는 `A/B` 텍스트 길이 `0–7`, 패턴 길이 `0–4`의 7,905개 입력 쌍과 확장한 `A/B/C` 텍스트 길이 `0–6`, 패턴 길이 `0–4`의 132,253개 입력 쌍을 독립 슬라이싱 정답과 대조한다. 두 범위 모두 Naive·KMP와 Boyer-Moore 세 모드의 일반·계측 결과를 확인한다.

규칙 모드 비교를 해석할 때는 완전 일치 이동과 전처리 비용을 함께 고려한다. 현재 모드 차이는 불일치 시 후보 선택뿐 아니라 완전 일치 후 이동도 포함한다. 또한 모드에 관계없이 두 전처리 테이블을 모두 생성하므로, 전처리를 포함한 비교는 비활성 규칙의 준비 비용도 포함한다. 검색 전용 비교는 별도로 보고하고, 전처리 포함 실행과 혼합해 합산하지 않는다.

Galil Rule이 없는 반복 완전 일치 입력 `text=A^1000`, `pattern=A^m`에서는 모든 BM 정렬이 완전 일치 후 1만큼 이동한다. 그러므로 Naive와 세 BM 모드는 검색 비교 `(1000-m+1)m`회를 수행하지만, KMP는 텍스트 문자마다 한 번씩 비교해 1,000회에 머문다. 모두 `1000-m+1`개의 겹치는 일치를 반환한다. 아래 검증은 실행시간이 아니라 검색 비교 횟수와 일치 개수의 이론값 대조다. BM 전처리 비교 횟수는 검색 비교와 별도다.

| 패턴 길이 `m` | 일치 개수 | Naive 이론/실측 검색 비교 | KMP 실측 검색 비교 | BM 각 모드 이론/실측 검색 비교 |
| ---: | ---: | ---: | ---: | ---: |
| 5 | 996 | 4,980 / 4,980 | 1,000 | 4,980 / 4,980 |
| 10 | 991 | 9,910 / 9,910 | 1,000 | 9,910 / 9,910 |
| 50 | 951 | 47,550 / 47,550 | 1,000 | 47,550 / 47,550 |
| 100 | 901 | 90,100 / 90,100 | 1,000 | 90,100 / 90,100 |

이 반복 입력은 Boyer-Moore가 검색 시작 위치를 건너뛰지 못하고 일치한 문자를 다음 정렬에서 재비교하는 한계를 드러낸다. 현재 BM 세 모드 모두 문자 비교 수가 패턴 길이에 비례해 늘며, Galil Rule을 적용한 선형 비교 보장은 없다.

대표 입력에서 실행한 것은 실행시간 벤치마크가 아니라 문자 비교와 이동 계측 검증이다. 난수 사례는 `random.Random(42)`로 `ABCD` 알파벳 텍스트 200자와 패턴 8자를 순서대로 생성했다. 반복 겹침 사례는 텍스트 `"ABAB" * 20`, 패턴 `"ABABAB"`이다. 표의 BM 전처리 비교는 해당 패턴의 Strong Good Suffix 준비 횟수이며, 검색 비교 및 이동 통계는 별도 검색 계측 실행에서 수집했다.

| 입력 | 알고리즘/모드 | 전처리 비교 | 검색 비교 | 이동 횟수 | 총 이동 거리 | 평균 이동 거리 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `A^40` / `A^15B` | Naive | 0 | 400 | — | — | — |
|  | KMP | 29 | 65 | — | — | — |
|  | BM Bad Character Only | 15 | 25 | 25 | 25 | 1.000 |
|  | BM Good Suffix Only | 15 | 25 | 25 | 25 | 1.000 |
|  | BM Both | 15 | 25 | 25 | 25 | 1.000 |
| seed 42 무작위 (`n=200`, `m=8`, 패턴 `DDDABABA`) | Naive | 0 | 249 | — | — | — |
|  | KMP | 9 | 246 | — | — | — |
|  | BM Bad Character Only | 9 | 69 | 46 | 196 | 4.261 |
|  | BM Good Suffix Only | 9 | 115 | 80 | 193 | 2.413 |
|  | BM Both | 9 | 57 | 35 | 193 | 5.514 |
| `("ABAB" * 20)` / `ABABAB` | Naive | 0 | 265 | — | — | — |
|  | KMP | 5 | 80 | — | — | — |
|  | BM Bad Character Only | 5 | 265 | 75 | 75 | 1.000 |
|  | BM Good Suffix Only | 5 | 228 | 38 | 76 | 2.000 |
|  | BM Both | 5 | 228 | 38 | 76 | 2.000 |

세 사례 모두 알고리즘이 같은 위치 결과를 반환했으며, 겹침 사례의 38개 일치도 빠짐없이 확인했다. 입력과 비교 횟수는 동작 검증 자료일 뿐 일반 실행시간 측정 결과가 아니다.

## 구현 현황

- Naive Search: 구현 완료, 단위 테스트 검증 완료
- KMP: 구현 완료, 기준 예제 및 전수 정확성 검증 완료
- Boyer-Moore: Bad Character 및 Strong Good Suffix 구현, 3개 규칙 모드·전처리 재사용·비교/이동 계측 검증 완료
- DAY 8 반복 문자열 실행시간 벤치마크: 42개 조건 측정 완료, 결과 및 미실행 범위는 [DAY 8 실험 기록](REPETITIVE_EXPERIMENTS.md) 참고
- DAY 10 전처리 시간·비교, tracemalloc 메모리, 전처리 재사용 및 알파벳 크기 통제 실험: [DAY 10 실험 기록](PREPROCESSING_MEMORY_EXPERIMENTS.md) 참고

## DAY 10 자료구조 및 메모리 관찰

보조 공간 복잡도는 결과 리스트를 제외한 기준이다: Naive `O(1)`, KMP LPS `O(m)`, 현재 BM Both `O(m)`. BM의 Bad Character 구조는 문자집합의 고정 크기 배열이 아니라 패턴에서 실제 등장한 문자만 저장하는 dict를 `MappingProxyType`으로 감싼 mapping이다. 테이블은 `BoyerMoorePreprocessing`의 `frozen, slots` dataclass에 있고 Good Suffix 표는 길이 `m+1`의 tuple이다. 따라서 BM 테이블의 dictionary 키 수는 `|Σ|`보다 패턴 내 고유 문자 수에 의해 결정된다.

이론적 보조 공간과 CPython 객체·allocator의 실제 메모리는 다르다. KMP list의 얕은 크기는 참조하는 Python int를 포함하지 않으며, BM container 크기 또한 mapping proxy가 참조하는 backing dict 및 항목 객체 전체를 단순 `getsizeof` 한 번으로 표현하지 못한다. DAY 10은 전처리 중 임시 배열까지 포함하는 Python 할당 peak를 tracemalloc으로 별도 측정했고 RSS로 해석하지 않는다. 모든 알고리즘의 반환 위치 리스트는 `O(k)`이며 반복 완전 일치에서는 결과가 preprocessing table보다 훨씬 커질 수 있다. 수치 및 추적 범위는 [DAY 10 실험 기록](PREPROCESSING_MEMORY_EXPERIMENTS.md)을 참고한다.
