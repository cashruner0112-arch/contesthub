# 공모전 허브 — GitHub Pages 24시간 자동 배포 키트

내 PC를 켜두지 않아도 GitHub Actions가 매일 한국시간 **오전 9시 / 오후 6시**에 위비티·링커리어·올콘·씽굿의 최신 공고를 자동 수집해 무료 웹사이트로 올려줍니다.

## 배포 방법 (약 3분, GitHub 웹사이트에서 클릭만으로 완료)

1. **GitHub 저장소 만들기**
   - [GitHub](https://github.com/new)에서 새 저장소를 만듭니다 (예: `contesthub`, **Public** 선택).

2. **파일 전체 업로드**
   - 이 압축을 푼 폴더 안의 파일들을 모두 업로드합니다.
   - 중요: 숨김 폴더인 `.github/workflows/update-contests.yml`도 꼭 함께 올라가야 자동 수집이 작동합니다. (Windows 탐색기에서 '숨긴 항목'을 켜거나, 터미널에서 `git push`를 사용하면 가장 깔끔합니다.)

3. **GitHub Pages 켜기**
   - 저장소 상단 **Settings → Pages** 이동
   - **Branch**를 `main` / `/(root)`로 선택하고 **Save** 클릭

4. **자동 업데이트 권한 켜기 & 첫 실행**
   - 저장소 상단 **Settings → Actions → General** 이동
   - 맨 아래 **Workflow permissions**에서 **Read and write permissions** 선택 후 **Save**
   - 상단 **Actions** 탭 → **Update Contests Dashboard** → **Run workflow** 버튼 클릭!

약 1분 뒤 `https://<내GitHub아이디>.github.io/<저장소이름>/` 주소로 접속하면 스마트폰·태블릿·학교 PC 어디서나 매일 자동 갱신되는 나만의 공모전 대시보드를 볼 수 있습니다.
