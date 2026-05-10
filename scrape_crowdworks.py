"""
CrowdWorks 非対面・PC作業案件スクレイパー

条件:
  1. 完全非対面（面談なし、オンライン完結）
  2. PCで完結する作業

使い方:
  pip install requests beautifulsoup4 pandas openpyxl
  python scrape_crowdworks.py

  # ページ数を指定
  python scrape_crowdworks.py --pages 5

  # キーワード追加
  python scrape_crowdworks.py --keywords "データ入力,ライター"

注意:
  このスクリプトはローカルPC（日本国内ネットワーク）での実行を想定しています。
  CrowdWorksの利用規約に従って、適切な間隔を置いてアクセスしてください。
"""

import re
import time
import argparse
import sys
from datetime import datetime
from urllib.parse import urlencode, urljoin

try:
    import requests
    from bs4 import BeautifulSoup
    import pandas as pd
except ImportError as e:
    print(f"必要なライブラリが不足しています: {e}")
    print("以下のコマンドでインストールしてください:")
    print("  pip install requests beautifulsoup4 pandas openpyxl")
    sys.exit(1)

BASE_URL = "https://crowdworks.jp"
SEARCH_URL = f"{BASE_URL}/public/jobs/search"

# 対面・出社・ミーティングを示すNGワード（これが含まれる案件を除外）
NG_KEYWORDS_TITLE = [
    "出社", "通勤", "オフィス", "対面", "来社", "常駐",
    "現地", "face to face", "Face to Face",
]

NG_KEYWORDS_DESC = [
    "出社必須", "通勤", "オフィス勤務", "対面面談", "来社",
    "常駐", "現地作業", "ビデオ通話必須", "zoom必須", "Teams必須",
    "面接あり", "顔合わせ必須",
]

# 在宅・PC作業を示すOKワード（スコアリング用）
OK_KEYWORDS = [
    "完全在宅", "フルリモート", "在宅ワーク", "リモートワーク",
    "PC作業", "PC一台", "PC完結", "オンライン完結",
    "非対面", "テキストのみ", "チャットのみ", "メールのみ",
    "顔出し不要", "カメラオフ", "音声なし",
    "在宅OK", "リモートOK", "場所不問",
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ja-JP,ja;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}


def build_search_url(page: int = 1, keywords: str = "", order: str = "new") -> str:
    """検索URLを構築する"""
    params = {
        "order": order,
        "page": page,
    }
    if keywords:
        params["search[keywords]"] = keywords
    return f"{SEARCH_URL}?{urlencode(params, encoding='utf-8')}"


def fetch_page(session: requests.Session, url: str, retry: int = 3) -> BeautifulSoup | None:
    """ページを取得してBeautifulSoupオブジェクトを返す"""
    for attempt in range(retry):
        try:
            resp = session.get(url, timeout=20)
            if resp.status_code == 200:
                return BeautifulSoup(resp.text, "html.parser")
            elif resp.status_code == 403:
                print(f"  [!] アクセス拒否 (403): {url}")
                print("      VPNや日本国内のネットワークから実行してください。")
                return None
            elif resp.status_code == 429:
                wait = 10 * (attempt + 1)
                print(f"  [!] レート制限 (429)、{wait}秒待機...")
                time.sleep(wait)
            else:
                print(f"  [!] HTTPエラー {resp.status_code}: {url}")
                return None
        except requests.RequestException as e:
            print(f"  [!] リクエストエラー (試行 {attempt+1}/{retry}): {e}")
            if attempt < retry - 1:
                time.sleep(3)
    return None


def parse_job_list(soup: BeautifulSoup) -> list[dict]:
    """検索結果ページから案件リストを抽出する"""
    jobs = []

    # CrowdWorksの案件リストのセレクタ（複数パターン対応）
    selectors = [
        "article.job_offer",
        "li.job_offer",
        "[class*='job_offer']",
        "article[data-job-id]",
        ".offer_list_item",
        "article",
    ]

    items = []
    for selector in selectors:
        items = soup.select(selector)
        if items:
            break

    if not items:
        # デバッグ用: ページ構造を確認
        print(f"  [!] 案件要素が見つかりません。ページの構造を確認中...")
        # タイトルタグを確認
        title = soup.find("title")
        if title:
            print(f"      ページタイトル: {title.text.strip()}")
        return jobs

    for item in items:
        job = parse_job_item(item)
        if job:
            jobs.append(job)

    return jobs


def parse_job_item(item) -> dict | None:
    """個別の案件要素から情報を抽出する"""
    try:
        # タイトルとURL
        title_elem = (
            item.find("h2")
            or item.find("h3")
            or item.find("a", class_=re.compile(r"title|name|job"))
            or item.find("a")
        )
        if not title_elem:
            return None

        title = title_elem.get_text(strip=True)
        if not title:
            return None

        # リンクURL
        link_elem = item.find("a", href=True)
        url = ""
        if link_elem:
            href = link_elem["href"]
            url = urljoin(BASE_URL, href) if href.startswith("/") else href

        # 報酬
        payment_elem = item.find(class_=re.compile(r"reward|payment|price|budget|amount"))
        payment = payment_elem.get_text(strip=True) if payment_elem else ""

        # 案件種別（固定/時間単価/タスク等）
        type_elem = item.find(class_=re.compile(r"type|category|label"))
        job_type = type_elem.get_text(strip=True) if type_elem else ""

        # 説明文（スニペット）
        desc_elem = item.find(class_=re.compile(r"desc|summary|detail|body|content"))
        description = desc_elem.get_text(strip=True) if desc_elem else ""

        # 応募数・残り時間
        meta_elems = item.find_all(class_=re.compile(r"meta|info|count|deadline|remain"))
        meta_text = " | ".join(e.get_text(strip=True) for e in meta_elems if e.get_text(strip=True))

        return {
            "タイトル": title,
            "URL": url,
            "報酬": payment,
            "種別": job_type,
            "説明": description,
            "メタ情報": meta_text,
            "取得日時": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
    except Exception as e:
        return None


def fetch_job_detail(session: requests.Session, url: str) -> dict:
    """案件詳細ページから追加情報を取得する"""
    soup = fetch_page(session, url)
    if not soup:
        return {}

    detail = {}

    # 作業環境・条件セクション
    sections = soup.find_all(class_=re.compile(r"condition|requirement|spec|detail|environment"))
    for section in sections:
        text = section.get_text(strip=True)
        if any(kw in text for kw in ["在宅", "リモート", "PC", "対面", "ミーティング"]):
            detail["条件詳細"] = text[:500]
            break

    # 全文テキスト（フィルタリング用）
    body = soup.find(id=re.compile(r"content|main|body")) or soup.find("main") or soup.body
    if body:
        detail["全文"] = body.get_text(separator=" ", strip=True)[:2000]

    return detail


def score_job(title: str, description: str, full_text: str = "") -> tuple[bool, int, list[str]]:
    """
    案件をスコアリングして条件に合致するか判定する

    Returns:
        (is_ok, score, matched_ok_keywords)
    """
    combined = f"{title} {description} {full_text}".lower()
    title_lower = title.lower()

    # NGワードチェック（タイトル）
    for ng in NG_KEYWORDS_TITLE:
        if ng.lower() in title_lower:
            return False, 0, []

    # NGワードチェック（説明文）
    for ng in NG_KEYWORDS_DESC:
        if ng.lower() in combined:
            return False, 0, []

    # OKワードのスコアリング
    matched = [kw for kw in OK_KEYWORDS if kw.lower() in combined]
    score = len(matched) * 10

    # 基本的な在宅ワードが含まれているかチェック
    basic_remote = any(kw in combined for kw in ["在宅", "リモート", "remote", "テレワーク"])
    if not basic_remote:
        # 在宅ワードがない場合は低スコア
        score = max(0, score - 5)

    return True, score, matched


def scrape_jobs(
    pages: int = 3,
    extra_keywords: list[str] | None = None,
    delay: float = 2.0,
    fetch_details: bool = False,
) -> list[dict]:
    """
    CrowdWorksをスクレイピングして案件リストを返す

    Args:
        pages: 取得するページ数
        extra_keywords: 追加の検索キーワード
        delay: リクエスト間の待機秒数
        fetch_details: 各案件の詳細ページも取得するか
    """
    session = requests.Session()
    session.headers.update(HEADERS)

    # 検索クエリのバリエーション
    search_queries = [
        "完全在宅",
        "フルリモート",
        "在宅ワーク PC",
        "リモートワーク 非対面",
    ]

    if extra_keywords:
        search_queries.extend(extra_keywords)

    all_jobs = []
    seen_urls = set()

    for query in search_queries:
        print(f"\n[検索クエリ] '{query}'")
        for page in range(1, pages + 1):
            url = build_search_url(page=page, keywords=query, order="new")
            print(f"  ページ {page}: {url}")

            soup = fetch_page(session, url)
            if not soup:
                break

            jobs = parse_job_list(soup)
            if not jobs:
                print(f"  → 案件が見つかりません（最終ページか構造変更の可能性）")
                break

            print(f"  → {len(jobs)} 件取得")

            for job in jobs:
                url_key = job.get("URL", "")
                if url_key and url_key in seen_urls:
                    continue
                seen_urls.add(url_key)

                if fetch_details and url_key:
                    print(f"     詳細取得: {url_key}")
                    detail = fetch_job_detail(session, url_key)
                    job.update(detail)
                    time.sleep(delay)

                all_jobs.append(job)

            time.sleep(delay)

    return all_jobs


def filter_and_score_jobs(jobs: list[dict]) -> list[dict]:
    """案件をフィルタリングしてスコアリングする"""
    results = []
    for job in jobs:
        title = job.get("タイトル", "")
        description = job.get("説明", "")
        full_text = job.get("全文", "")

        is_ok, score, matched = score_job(title, description, full_text)

        if is_ok:
            job["スコア"] = score
            job["マッチキーワード"] = ", ".join(matched)
            job["判定"] = "○ 条件合致" if score >= 10 else "△ 要確認"
            results.append(job)

    # スコア降順でソート
    results.sort(key=lambda x: x.get("スコア", 0), reverse=True)
    return results


def save_results(jobs: list[dict], output_prefix: str = "crowdworks_jobs") -> tuple[str, str]:
    """結果をCSVとExcelに保存する"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = f"{output_prefix}_{timestamp}.csv"
    xlsx_path = f"{output_prefix}_{timestamp}.xlsx"

    # 出力列の順序
    columns = [
        "判定", "スコア", "タイトル", "報酬", "種別",
        "URL", "説明", "マッチキーワード", "メタ情報", "取得日時",
    ]

    df = pd.DataFrame(jobs)

    # 存在しない列を空で追加
    for col in columns:
        if col not in df.columns:
            df[col] = ""

    # 余分な列を除外
    extra_cols = [c for c in df.columns if c not in columns]
    df = df[columns + extra_cols]

    # CSV保存
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")

    # Excel保存（書式付き）
    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="案件リスト")

        ws = writer.sheets["案件リスト"]

        # 列幅調整
        col_widths = {
            "判定": 12, "スコア": 8, "タイトル": 50, "報酬": 15,
            "種別": 12, "URL": 60, "説明": 60, "マッチキーワード": 30,
            "メタ情報": 20, "取得日時": 18,
        }
        for i, col in enumerate(df.columns, 1):
            width = col_widths.get(col, 20)
            ws.column_dimensions[ws.cell(1, i).column_letter].width = width

        # ヘッダー行のスタイル
        from openpyxl.styles import Font, PatternFill, Alignment
        header_fill = PatternFill(start_color="2F75B6", end_color="2F75B6", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")

        # 条件付き色分け（判定列）
        green_fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
        yellow_fill = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
        for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
            judgement_cell = row[0]
            if judgement_cell.value == "○ 条件合致":
                for cell in row:
                    cell.fill = green_fill
            elif judgement_cell.value == "△ 要確認":
                for cell in row:
                    cell.fill = yellow_fill

        # URL列をハイパーリンクに
        url_col_idx = columns.index("URL") + 1
        for row in ws.iter_rows(min_row=2, max_row=ws.max_row, min_col=url_col_idx, max_col=url_col_idx):
            for cell in row:
                if cell.value and cell.value.startswith("http"):
                    cell.hyperlink = cell.value
                    cell.font = Font(color="0563C1", underline="single")

    return csv_path, xlsx_path


def main():
    parser = argparse.ArgumentParser(
        description="CrowdWorks 非対面・PC作業案件スクレイパー",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--pages", type=int, default=3, help="各クエリで取得するページ数 (デフォルト: 3)")
    parser.add_argument("--keywords", type=str, default="", help="追加検索キーワード（カンマ区切り）")
    parser.add_argument("--delay", type=float, default=2.0, help="リクエスト間の待機秒数 (デフォルト: 2.0)")
    parser.add_argument("--details", action="store_true", help="各案件の詳細ページも取得する（時間がかかります）")
    parser.add_argument("--output", type=str, default="crowdworks_jobs", help="出力ファイル名プレフィックス")
    args = parser.parse_args()

    extra_keywords = [k.strip() for k in args.keywords.split(",") if k.strip()] if args.keywords else None

    print("=" * 60)
    print("CrowdWorks 非対面・PC作業案件スクレイパー")
    print("=" * 60)
    print(f"取得ページ数: {args.pages} ページ/クエリ")
    print(f"待機時間: {args.delay} 秒")
    print(f"詳細取得: {'あり' if args.details else 'なし'}")
    if extra_keywords:
        print(f"追加キーワード: {extra_keywords}")
    print()

    # スクレイピング実行
    print("[1/3] スクレイピング開始...")
    jobs = scrape_jobs(
        pages=args.pages,
        extra_keywords=extra_keywords,
        delay=args.delay,
        fetch_details=args.details,
    )

    if not jobs:
        print("\n[!] 案件が取得できませんでした。")
        print("    - 日本国内のネットワークから実行してください")
        print("    - VPNを使用している場合は一時的にオフにしてください")
        sys.exit(1)

    print(f"\n[2/3] フィルタリング・スコアリング中... (取得: {len(jobs)} 件)")
    filtered = filter_and_score_jobs(jobs)

    print(f"[3/3] 結果保存中... (絞り込み後: {len(filtered)} 件)")
    csv_path, xlsx_path = save_results(filtered, args.output)

    print()
    print("=" * 60)
    print("完了!")
    print(f"  CSV:   {csv_path}")
    print(f"  Excel: {xlsx_path}")
    print()

    # サマリー表示
    ok_count = sum(1 for j in filtered if j.get("判定") == "○ 条件合致")
    check_count = sum(1 for j in filtered if j.get("判定") == "△ 要確認")
    print(f"  ○ 条件合致: {ok_count} 件")
    print(f"  △ 要確認:   {check_count} 件")
    print(f"  合計:       {len(filtered)} 件")
    print()

    if filtered:
        print("--- トップ10案件 ---")
        for i, job in enumerate(filtered[:10], 1):
            print(f"{i:2}. [{job.get('判定', '')}] {job.get('タイトル', '')[:50]}")
            print(f"    報酬: {job.get('報酬', 'N/A')} | スコア: {job.get('スコア', 0)}")
            print(f"    URL: {job.get('URL', '')}")
            print()


if __name__ == "__main__":
    main()
