# 알고리즘 및 공통 인터페이스

## 공통 호출 계약

검색 함수는 `search(text: str, pattern: str) -> list[int]` 형태로 호출하며, 텍스트에서 패턴이 시작되는 모든 인덱스를 0-based 오름차순으로 반환한다. 겹치는 일치도 포함한다. 빈 패턴은 `0`부터 `len(text)`까지 모든 문자열 경계와 일치한다.

일반 검색과 비교 횟수 계측은 별도 함수로 제공한다. 일반 함수는 실행 시간 측정에 계측 비용이 섞이지 않도록 문자 비교 횟수를 세지 않는다. 계측 함수는 `(positions: list[int], comparisons: int)`를 반환한다. 알고리즘별 함수 이름에만 알고리즘을 표시하고 같은 입력 및 반환 계약을 유지한다.

현재 구현은 다음 두 함수다.

```python
from src.naive import naive_search, naive_search_with_comparisons

positions = naive_search("AAAAA", "AAA")  # [0, 1, 2]
positions, comparisons = naive_search_with_comparisons("AAAAA", "AAA")
# ([0, 1, 2], 9)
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

## 구현 현황

- Naive Search: 구현 완료, 단위 테스트 검증 완료
- KMP: 미구현
- Boyer-Moore: 미구현
- 성능 측정: 시작하지 않음
