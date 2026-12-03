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

## 구현 현황

- Naive Search: 구현 완료, 단위 테스트 검증 완료
- KMP: 구현 완료, 기준 예제 및 전수 정확성 검증 완료
- Boyer-Moore: 미구현
- 실행시간 성능 벤치마크: 시작하지 않음
