#!/usr/bin/env python3
"""
ContestHub 국내 공모전 자동 수집기 (위비티 · 올콘 · 씽굿 · 링커리어)
- 수집 결과를 대시보드(contest_dashboard.html)의 'JSON 불러오기' 형식(contests.json)으로 저장합니다.
- 건국대 전자공학부 2학년 기준 전공 적합도 점수와 추천 태그를 자동으로 계산합니다.

사용 예:
  python fetch_contests.py --pages 3 --output contests.json
  python fetch_contests.py --pages 2 --watch 6   # 6시간마다 자동 갱신
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import webbrowser
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}

STANDARD_CATEGORIES = [
    "IT/AI/공학",
    "창업/스타트업",
    "기획/아이디어",
    "디자인/예술",
    "영상/콘텐츠",
    "문학/콘텐츠",
]


def normalize_category(raw_text: str) -> str:
    t = (raw_text or "").lower()
    if any(k in t for k in ["it", "sw", "ai", "과학", "공학", "게임", "소프트웨어", "개발", "데이터", "반도체", "전자", "웹", "모바일"]):
        return "IT/AI/공학"
    if any(k in t for k in ["창업", "스타트업", "취업", "비즈니스"]):
        return "창업/스타트업"
    if any(k in t for k in ["디자인", "미술", "캐릭터", "웹툰", "건축", "인테리어", "사진"]):
        return "디자인/예술"
    if any(k in t for k in ["영상", "ucc", "숏폼", "광고", "마케팅"]):
        return "영상/콘텐츠"
    if any(k in t for k in ["문학", "글", "시나리오", "소설", "에세이", "수기", "논문"]):
        return "문학/콘텐츠"
    return "기획/아이디어"


def score_for_konkuk_ee(title: str, category: str, organizer: str = "", prize_text: str = "") -> tuple[list[str], int, str]:
    """건국대 전자공학부 2학년 기준 관심 태그, 기본 적합도 점수(20~98), 추천 이유 생성."""
    blob = f"{title} {category} {organizer} {prize_text}".lower()
    tags: list[str] = []
    score = 45

    if re.search(r"(전자|반도체|회로|임베디드|하드웨어|iot|로봇|메이커|센서|드론|아두이노|fpga|pcb)", blob):
        tags.append("메이커·하드웨어")
        score = max(score, 93)
    if re.search(r"(ai|인공지능|llm|에이전트|딥러닝|머신러닝|데이터|자율주행)", blob):
        tags.append("AI·에이전트")
        score = max(score, 89)
    if re.search(r"(sw|소프트웨어|개발|코딩|앱|웹|해커톤|게임|프로그래밍|알고리즘|api|보안|클라우드)", blob):
        tags.append("SW·개발")
        score = max(score, 85)
    if re.search(r"(창업|스타트업|ir|기술창업|예비창업)", blob):
        tags.append("기술창업")
        score = max(score, 79)
    if re.search(r"(제품|산업디자인|컨셉|ux|ui|디바이스|디자인)", blob):
        tags.append("제품·컨셉디자인")
        score = max(score, 70)

    if category == "IT/AI/공학":
        score = max(score, 82)
    if any(k in blob for k in ["대학생", "이공계", "과기정통부", "과학기술정보통신부", "산업통상자원부"]):
        score = min(98, score + 3)

    if score >= 88:
        reason = "전자공학·임베디드·AI·SW 핵심 분야와 직결되어 건국대 전자공학부 2학년 전공 포트폴리오로 강력 추천합니다."
    elif score >= 75:
        reason = "전공 역량을 실전 프로젝트나 융합 팀 활동으로 확장하기 좋은 공모전입니다."
    else:
        reason = "다양한 분야의 대외활동 경험을 넓히고 싶을 때 참고할 수 있는 공고입니다."
    return tags, score, reason


def parse_dday_to_deadline(text: str, today: date) -> str:
    """'D-15', '2027-01-31', '2027.01.31' 등의 문자열에서 YYYY-MM-DD 마감일 추출."""
    if not text:
        return (today + timedelta(days=30)).isoformat()

    # 1) YYYY-MM-DD or YYYY.MM.DD (기간이면 마지막 날짜 선택)
    full_dates = re.findall(r"(20\d{2})[.\-/](\d{1,2})[.\-/](\d{1,2})", text)
    if full_dates:
        y, m, d = map(int, full_dates[-1])
        try:
            return date(y, m, d).isoformat()
        except ValueError:
            pass

    # 2) YY.MM.DD
    short_dates = re.findall(r"\b(\d{2})[.\-/](\d{1,2})[.\-/](\d{1,2})\b", text)
    if short_dates:
        y, m, d = map(int, short_dates[-1])
        try:
            return date(2000 + y, m, d).isoformat()
        except ValueError:
            pass

    # 3) D-N / D+N
    m_dday = re.search(r"D\s*([+-])\s*(\d+)", text, re.IGNORECASE)
    if m_dday:
        sign, num = m_dday.group(1), int(m_dday.group(2))
        delta = num if sign == "-" else -num
        return (today + timedelta(days=delta)).isoformat()

    if "오늘마감" in text or "D-DAY" in text.upper():
        return today.isoformat()

    return (today + timedelta(days=30)).isoformat()


def make_contest_id(source: str, title: str, url: str) -> str:
    digest = hashlib.md5(f"{source}|{title}|{url}".encode("utf-8")).hexdigest()[:10]
    return f"{source[:2]}-{digest}"


def fetch_wevity(session: requests.Session, pages: int, today: date) -> list[dict[str, Any]]:
    """위비티(wevity.com) 접수중 공모전 목록 수집."""
    results: list[dict[str, Any]] = []
    base_url = "https://www.wevity.com/"
    for page in range(1, pages + 1):
        url = f"https://www.wevity.com/?c=find&s=1&gub=1&gp={page}"
        try:
            resp = session.get(url, headers=HEADERS, timeout=12)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            rows = soup.select("ul.list > li")
            for li in rows:
                if "top" in (li.get("class") or []):
                    continue
                tit_a = li.select_one("div.tit a")
                if not tit_a:
                    continue
                title = tit_a.get_text(" ", strip=True)
                # 배지 텍스트(SPECIAL, IDEA 등) 정리
                for span in tit_a.select("span"):
                    badge_txt = span.get_text(" ", strip=True)
                    if badge_txt:
                        title = title.replace(badge_txt, "").strip()
                href = urljoin(base_url, tit_a.get("href", ""))
                sub_cat = li.select_one("div.sub-tit")
                raw_cat = sub_cat.get_text(" ", strip=True) if sub_cat else ""
                org_el = li.select_one("div.organ")
                organizer = org_el.get_text(" ", strip=True) if org_el else "주최사 확인"
                day_el = li.select_one("div.day")
                day_txt = day_el.get_text(" ", strip=True) if day_el else ""
                if "마감" in day_txt and "임박" not in day_txt and "D-" not in day_txt:
                    continue

                deadline = parse_dday_to_deadline(day_txt, today)
                category = normalize_category(f"{raw_cat} {title}")
                tags, base_score, reason = score_for_konkuk_ee(title, category, organizer)
                results.append(
                    {
                        "id": make_contest_id("wevity", title, href),
                        "title": title,
                        "source": "위비티",
                        "organizer": organizer,
                        "category": category,
                        "startDate": today.isoformat(),
                        "deadline": deadline,
                        "announcementDate": "",
                        "announcementNote": "주최측 공고 확인",
                        "target": "대학생 및 일반인",
                        "prizeText": "위비티 공고 참조",
                        "prizeValue": 0,
                        "url": href,
                        "tags": tags,
                        "baseScore": base_score,
                        "reason": reason,
                    }
                )
            time.sleep(0.8)
        except Exception as exc:
            print(f"[위비티 p.{page}] 수집 실패: {exc}", file=sys.stderr)
    return results


def fetch_allcon(session: requests.Session, pages: int, today: date) -> list[dict[str, Any]]:
    """올콘(all-con.co.kr) 공모전 목록 수집."""
    results: list[dict[str, Any]] = []
    base_url = "https://www.all-con.co.kr/"
    for page in range(1, pages + 1):
        url = f"https://www.all-con.co.kr/list/contest/1/{page}?sortname=cl_order&sortorder=asc"
        try:
            resp = session.get(url, headers=HEADERS, timeout=12)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            rows = soup.select("table tbody tr")
            for tr in rows:
                a = tr.select_one("a[href*='/view/contest/']")
                if not a:
                    continue
                title = a.get_text(" ", strip=True)
                href = urljoin(base_url, a.get("href", ""))
                tds = [td.get_text(" ", strip=True) for td in tr.select("td")]
                row_text = " ".join(tds)
                organizer = tds[1] if len(tds) > 1 and tds[1] else "주최사 확인"
                deadline = parse_dday_to_deadline(row_text, today)
                category = normalize_category(f"{row_text} {title}")
                tags, base_score, reason = score_for_konkuk_ee(title, category, organizer)
                results.append(
                    {
                        "id": make_contest_id("allcon", title, href),
                        "title": title,
                        "source": "올콘",
                        "organizer": organizer,
                        "category": category,
                        "startDate": today.isoformat(),
                        "deadline": deadline,
                        "announcementDate": "",
                        "announcementNote": "주최측 공고 확인",
                        "target": "대학생 및 일반인",
                        "prizeText": "올콘 공고 참조",
                        "prizeValue": 0,
                        "url": href,
                        "tags": tags,
                        "baseScore": base_score,
                        "reason": reason,
                    }
                )
            time.sleep(0.8)
        except Exception as exc:
            print(f"[올콘 p.{page}] 수집 실패: {exc}", file=sys.stderr)
    return results


def fetch_thinkgood(session: requests.Session, pages: int, today: date) -> list[dict[str, Any]]:
    """씽굿(thinkcontest.com) 모바일/웹 접수중 목록 수집."""
    results: list[dict[str, Any]] = []
    base_url = "https://www.thinkcontest.com/"
    for page in range(1, pages + 1):
        url = f"https://www.thinkcontest.com/thinkgood/user/contest/index.do?pageIndex={page}"
        try:
            resp = session.get(url, headers=HEADERS, timeout=12)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            for a in soup.select("a[href*='contest_pk=']"):
                title = a.get_text(" ", strip=True)
                if len(title) < 4:
                    continue
                href = urljoin(base_url, a.get("href", ""))
                parent = a.find_parent("tr") or a.find_parent("li") or a.parent
                block_text = parent.get_text(" ", strip=True) if parent else title
                deadline = parse_dday_to_deadline(block_text, today)
                category = normalize_category(block_text)
                tags, base_score, reason = score_for_konkuk_ee(title, category)
                results.append(
                    {
                        "id": make_contest_id("thinkgood", title, href),
                        "title": title,
                        "source": "씽굿",
                        "organizer": "씽굿 공고 확인",
                        "category": category,
                        "startDate": today.isoformat(),
                        "deadline": deadline,
                        "announcementDate": "",
                        "announcementNote": "주최측 공고 확인",
                        "target": "대학생 및 일반인",
                        "prizeText": "씽굿 공고 참조",
                        "prizeValue": 0,
                        "url": href,
                        "tags": tags,
                        "baseScore": base_score,
                        "reason": reason,
                    }
                )
            time.sleep(0.8)
        except Exception as exc:
            print(f"[씽굿 p.{page}] 수집 실패: {exc}", file=sys.stderr)
    return results


def fetch_linkareer(session: requests.Session, pages: int, today: date) -> list[dict[str, Any]]:
    """링커리어(linkareer.com) 공개 GraphQL API에서 공모전 목록 수집."""
    results: list[dict[str, Any]] = []
    api_url = "https://api.linkareer.com/graphql"
    query = """
    query ActivityList($filterBy: ActivityFilterInput, $page: Int, $pageSize: Int) {
      activities(filterBy: $filterBy, page: $page, pageSize: $pageSize) {
        nodes {
          id
          title
          organizationName
          recruitStartAt
          recruitCloseAt
          categories { name }
        }
      }
    }
    """
    for page in range(1, pages + 1):
        payload = {
            "operationName": "ActivityList",
            "variables": {
                "filterBy": {"status": "OPEN", "activityTypeID": "3"},
                "page": page,
                "pageSize": 20,
            },
            "query": query,
        }
        try:
            resp = session.post(
                api_url,
                json=payload,
                headers={**HEADERS, "Origin": "https://linkareer.com", "Referer": "https://linkareer.com/"},
                timeout=12,
            )
            resp.raise_for_status()
            data = resp.json()
            nodes = (((data or {}).get("data") or {}).get("activities") or {}).get("nodes") or []
            for item in nodes:
                title = (item.get("title") or "").strip()
                if not title:
                    continue
                act_id = item.get("id", "")
                href = f"https://linkareer.com/activity/{act_id}"
                organizer = (item.get("organizationName") or "주최사 확인").strip()
                close_ms = item.get("recruitCloseAt")
                start_ms = item.get("recruitStartAt")
                deadline = (
                    datetime.fromtimestamp(close_ms / 1000).date().isoformat()
                    if isinstance(close_ms, (int, float))
                    else (today + timedelta(days=30)).isoformat()
                )
                start_date = (
                    datetime.fromtimestamp(start_ms / 1000).date().isoformat()
                    if isinstance(start_ms, (int, float))
                    else today.isoformat()
                )
                cats = " ".join(c.get("name", "") for c in (item.get("categories") or []))
                category = normalize_category(f"{cats} {title}")
                tags, base_score, reason = score_for_konkuk_ee(title, category, organizer)
                results.append(
                    {
                        "id": f"lk-{act_id}",
                        "title": title,
                        "source": "링커리어",
                        "organizer": organizer,
                        "category": category,
                        "startDate": start_date,
                        "deadline": deadline,
                        "announcementDate": "",
                        "announcementNote": "주최측 공고 확인",
                        "target": "대학생 및 일반인",
                        "prizeText": "링커리어 공고 참조",
                        "prizeValue": 0,
                        "url": href,
                        "tags": tags,
                        "baseScore": base_score,
                        "reason": reason,
                    }
                )
            time.sleep(0.8)
        except Exception as exc:
            print(f"[링커리어 p.{page}] 수집 실패 (API 정책 변경 시 스킵): {exc}", file=sys.stderr)
            break
    return results


def deduplicate_and_filter(items: list[dict[str, Any]], today: date, include_closed: bool) -> list[dict[str, Any]]:
    seen: set[str] = set()
    cleaned: list[dict[str, Any]] = []
    for item in items:
        norm_title = re.sub(r"\s+", "", item.get("title", "")).lower()
        key = f"{norm_title}|{item.get('deadline', '')}"
        if not norm_title or key in seen:
            continue
        if not include_closed:
            try:
                if date.fromisoformat(item["deadline"]) < today:
                    continue
            except ValueError:
                pass
        seen.add(key)
        cleaned.append(item)

    cleaned.sort(key=lambda x: x.get("deadline", "9999-12-31"))
    return cleaned


def run_once(pages: int, output_path: Path, include_closed: bool, template_path: Path | None = None, html_out_path: Path | None = None) -> int:
    today = date.today()
    session = requests.Session()
    all_items: list[dict[str, Any]] = []

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 국내 공모전 수집 시작 (사이트당 {pages}페이지)...")
    for name, fn in [
        ("위비티", fetch_wevity),
        ("링커리어", fetch_linkareer),
        ("올콘", fetch_allcon),
        ("씽굿", fetch_thinkgood),
    ]:
        batch = fn(session, pages, today)
        print(f"  - {name}: {len(batch)}건 수집")
        all_items.extend(batch)

    final_list = deduplicate_and_filter(all_items, today, include_closed)
    payload = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "total": len(final_list),
        "contests": final_list,
    }
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"완료! 총 {len(final_list)}건이 '{output_path}'에 저장되었습니다.")

    template_html = template_path or Path(__file__).with_name("template.html")
    if not template_html.exists():
        template_html = Path(__file__).with_name("contest_dashboard.html")
    out_html = html_out_path or output_path.with_name("index.html")
    if template_html.exists() and final_list:
        raw_html = template_html.read_text(encoding="utf-8")
        safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\/")
        inject = f"<script>window.__PRELOADED_CONTESTS__ = {safe_json};</script>"
        if "<!-- CONTESTHUB_PRELOAD_SLOT -->" in raw_html:
            built = raw_html.replace("<!-- CONTESTHUB_PRELOAD_SLOT -->", inject, 1)
            out_html.write_text(built, encoding="utf-8")
            print(f"대시보드 HTML 갱신 완료: '{out_html}' ({len(final_list)}건)")
    elif not final_list:
        print("[안내] 수집된 신규 공고가 0건이어서 기존 index.html을 유지합니다.")
    return len(final_list)


def main() -> None:
    parser = argparse.ArgumentParser(description="국내 주요 공모전 사이트 통합 수집기")
    parser.add_argument("--pages", type=int, default=3, help="사이트당 수집할 페이지 수 (기본값: 3)")
    parser.add_argument("--output", type=str, default="contests.json", help="저장할 JSON 파일 경로")
    parser.add_argument("--include-closed", action="store_true", help="마감된 공고도 포함")
    parser.add_argument("--watch", type=float, default=0, help="주기적 자동 수집 간격(시간 단위, 0이면 1회 실행)")
    parser.add_argument("--template", type=str, default="template.html", help="HTML 템플릿 경로")
    parser.add_argument("--html-out", type=str, default="index.html", help="생성할 대시보드 HTML 경로")
    parser.add_argument("--open", action="store_true", help="수집 후 대시보드를 브라우저로 자동 실행")
    args = parser.parse_args()

    out = Path(args.output)
    tpl = Path(args.template)
    html_out = Path(args.html_out)
    if args.watch and args.watch > 0:
        print(f"자동 주기 수집 모드 활성화: {args.watch}시간 간격 (중지: Ctrl+C)")
        while True:
            run_once(args.pages, out, args.include_closed, tpl, html_out)
            time.sleep(int(args.watch * 3600))
    else:
        count = run_once(args.pages, out, args.include_closed, tpl, html_out)
        if args.open:
            target = html_out if html_out.exists() and count > 0 else tpl
            webbrowser.open(target.resolve().as_uri())


if __name__ == "__main__":
    main()
