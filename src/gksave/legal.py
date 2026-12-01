"""Static notices for the public site."""

from .config import SITE_URL

CONTACT_URL = "https://forms.gle/cAsUoUvSBDSrTdHw5"
FOOTER_LINKS = f"""<nav aria-label="사이트 고지">
  <a href="privacy.html" id="privacy">개인정보처리방침</a>
  <a href="terms.html">이용약관</a>
  <a href="{CONTACT_URL}">운영자 문의</a>
</nav>"""

_PRIVACY = f"""
<p>개정일 <time datetime="2026-11-30">2026년 11월 30일</time></p>
<p>GK Save는 FC온라인 공식경기 골키퍼 통계를 제공하는 팬 사이트입니다. 공개 통계와 선수 카드 편집기는 계정 없이 이용할 수 있습니다.</p>

<h2>1. 경기 데이터와 공개 통계</h2>
<p>NEXON Open API에서 경기 기록과 경기 참여자의 게임 닉네임·계정 식별자 등 원본에 포함된 정보를 수집합니다. 경기 수집·중복 확인, 카드별 선방률과 같은 이용자 내 강화 비교, 특정 계정에 표본이 편중됐는지 확인하는 데 사용합니다. 원본은 운영 환경에 보관하며, 사이트에는 게임 이용자의 닉네임이나 계정 식별자 대신 카드와 조합 단위의 집계 결과를 공개합니다.</p>
<p>화면에 표시하는 집계 기간과 원본 보관 기간은 서로 다릅니다. 원본은 통계 재계산과 검증에 필요한 동안 보관합니다. 경기 데이터에 대한 열람이나 삭제 등은 아래 문의 양식으로 요청할 수 있습니다.</p>

<h2>2. 브라우저에 저장되는 정보</h2>
<p>리더보드의 최근 팀컬러 검색어는 최대 3개를 브라우저에 저장합니다. 검색어 자체는 서버로 전송하지 않으며, 새 검색어로 대체되거나 사용자가 최근 검색 또는 사이트 데이터를 삭제할 때까지 남습니다.</p>
<p>선수 카드 편집기에 넣은 사진과 입력값은 브라우저 메모리에서 처리합니다. 배경 제거도 기기에서 실행되며 사진이나 편집 내용을 서버에 업로드하지 않습니다. 페이지를 닫거나 새로고침하면 편집 내용이 사라지고, PNG로 내보낸 파일은 이용자의 기기에 저장됩니다.</p>

<h2>3. 선택 기능인 Google 로그인과 관심 카드 저장</h2>
<p>로그인·저장 기능을 사용할 수 있는 경우, Google 계정으로 로그인하면 Supabase Auth가 계정 식별자, 이메일과 기본 프로필 정보를 인증에 사용합니다. GK Save는 계정별로 팀컬러, 후보 급여 범위, 현재 골키퍼, 최소 경기수와 관심 카드의 ID·강화 단계를 Supabase에 저장합니다. 계정별 저장 데이터에는 본인만 접근할 수 있도록 권한을 제한합니다.</p>
<p>로그인 세션은 브라우저에 보관됩니다. 로그인 후 진행하던 동작을 이어갈 수 있도록 같은 탭에 초안을 저장하며, 10분이 지난 초안은 복원하지 않습니다. 관심 카드는 화면에서 해제할 수 있고, 저장 조건은 새 조건으로 덮어쓸 수 있습니다. 계정과 저장 데이터는 계정 삭제 요청이 처리될 때까지 보관합니다. 로그아웃은 로그인 세션을 종료하며, 계정 삭제는 아래 문의 양식으로 요청할 수 있습니다.</p>
<p>인증과 저장에는 <a href="https://policies.google.com/privacy?hl=ko">Google</a>과 <a href="https://supabase.com/privacy">Supabase</a>의 서비스가 사용됩니다.</p>

<h2>4. 방문 통계, 사이트 제공 및 문의</h2>
<ul>
  <li><strong>넥슨</strong>은 방문 통계를 위해 방문 페이지·유입 페이지 주소, 사이트 도메인과 화면 크기를 처리합니다. 선수 이미지 제공과 통계 수집 중 IP 주소 등 접속 정보가 전달될 수 있습니다. <a href="https://member.nexon.com/policy/privacy.aspx">넥슨 개인정보처리방침</a></li>
  <li><strong>Cloudflare</strong>는 사이트 제공과 보안을 위해 IP 주소와 요청·접속 정보를 처리할 수 있습니다. <a href="https://www.cloudflare.com/privacypolicy/">Cloudflare 개인정보처리방침</a></li>
  <li><strong>Google Forms</strong>로 문의를 접수합니다. 제출 내용과 자발적으로 남긴 연락처는 문의 확인과 답변에 사용하며, 처리 완료 후 삭제합니다. <a href="https://policies.google.com/privacy?hl=ko">Google 개인정보처리방침</a></li>
</ul>
<p>Cloudflare, Google, Supabase가 제공하는 기능을 이용하면 해당 서비스의 운영 환경에 따라 정보가 대한민국 밖에서 처리될 수 있습니다.</p>

<h2>5. Google AdSense 광고와 쿠키</h2>
<p>이 사이트는 Google AdSense 광고 코드를 사용합니다. 광고를 요청하고 제공하는 과정에서 Google 및 제3자 광고 공급업체는 광고 제공·맞춤 설정·효과 측정을 위해 브라우저에 쿠키를 저장하거나 읽을 수 있습니다. 웹 비콘, IP 주소, 방문 페이지 주소와 기타 온라인 식별자를 이용해 이 사이트와 다른 사이트에서의 방문 정보를 수집할 수 있습니다. <a href="https://policies.google.com/technologies/partner-sites?hl=ko">Google이 파트너 사이트에서 정보를 사용하는 방법</a></p>
<p>맞춤 광고는 <a href="https://myadcenter.google.com/">Google 내 광고 센터</a>에서 끌 수 있습니다. <a href="https://www.aboutads.info/choices/">제3자 광고 쿠키 설정</a>에서 참여 업체별 설정을 확인하거나, 브라우저에서 쿠키를 차단·삭제할 수 있습니다.</p>

<h2>6. 정보 보관, 삭제 및 권리 행사</h2>
<p>처리 목적을 달성한 정보와 삭제 요청이 받아들여진 정보는 해당 저장소에서 삭제합니다. 법령상 보존 의무가 있는 정보는 해당 기간 동안 보관합니다. 외부 서비스가 자체적으로 수집하는 정보의 보관·삭제 정책은 각 서비스의 개인정보처리방침에서 확인할 수 있습니다.</p>
<p>개인정보 관련 문의는 GK Save 운영자가 받습니다. 본인 또는 법정대리인은 <a href="{CONTACT_URL}">운영자 문의 양식</a>에서 정보의 열람·정정·삭제·처리정지나 동의 철회를 요청할 수 있습니다. 요청을 처리하는 데 필요한 내용과 회신 방법을 남겨 주세요. 비밀번호와 주민등록번호는 보내지 마세요.</p>
<p>개인정보 침해 상담·신고는 <a href="https://privacy.kisa.or.kr/">개인정보침해 신고센터</a>(국번 없이 118), 분쟁 조정은 <a href="https://www.kopico.go.kr/">개인정보분쟁조정위원회</a>에서 신청할 수 있습니다.</p>
"""

_TERMS = f"""
<p>작성일 <time datetime="2026-11-30">2026년 11월 30일</time></p>

<h2>서비스 이용</h2>
<p>GK Save는 FC온라인 골키퍼 통계, 카드 비교, 선수 카드 편집을 제공하는 비공식 팬 사이트입니다. 넥슨 또는 EA SPORTS와 제휴하거나 이들을 대리하지 않습니다. 사이트에는 외부 광고나 링크가 표시될 수 있습니다.</p>

<h2>데이터 출처와 권리</h2>
<p>경기 통계는 <a href="https://openapi.nexon.com/ko/">NEXON Open API</a>의 FC온라인 경기 데이터를 가공해 제공합니다. 선수 부가정보에는 <a href="https://fconline.nexon.com/datacenter">FC온라인 데이터센터</a>와 <a href="https://fc-info.com/">FC INFO</a>의 자료도 사용합니다. 게임 명칭, 로고, 선수 이미지, 카드 디자인, 엠블럼과 글꼴의 권리는 넥슨, EA 및 각 권리자에게 있습니다.</p>
<p>선수 카드 제작에는 사용 권한이 있는 사진과 정보만 사용해 주세요. 제작한 카드가 게임의 공식 카드로 오인되지 않도록 공유 시 팬 제작물임을 밝혀 주세요. 카드 제작이나 PNG 저장으로 게임 이미지나 타인의 사진을 재사용할 권리를 취득하는 것은 아닙니다.</p>

<h2>통계의 해석과 정정</h2>
<p>선방률·GSAx·센터백 조합 수치는 수집된 경기 표본을 분석한 참고 자료입니다. 표본 구성, 상대 슛 난이도, 사용자 실력과 전술의 영향을 받을 수 있습니다. 특정 카드의 성능이나 경기 결과는 보장할 수 없으며, 지표의 정의와 집계 기간은 순위표에서 확인할 수 있습니다.</p>
<p>통계 오류나 저작권·초상권 침해를 발견하면 <a href="{CONTACT_URL}">운영자 문의 양식</a>에 해당 페이지 주소, 자료와 정정 또는 삭제 요청 내용을 남겨 주세요.</p>

<h2>개인정보</h2>
<p>게임 데이터와 방문 정보의 처리, 로그인·저장, 광고 및 권리 행사 방법은 <a href="privacy.html">개인정보처리방침</a>에서 안내합니다.</p>
"""


def pages() -> dict[str, str]:
    return {
        slug: f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title} | GK Save</title>
  <link rel="canonical" href="{SITE_URL}{slug}">
  <style>
    html{{background:#04060f;color:#eaeefb}}
    body{{box-sizing:border-box;max-width:780px;margin:auto;padding:24px 20px 48px;
      font:1rem/1.75 system-ui,sans-serif;overflow-wrap:anywhere}}
    h1{{font-size:clamp(1.75rem,6vw,2.4rem);line-height:1.25}}
    h2{{margin-top:2rem;font-size:1.22rem;line-height:1.4}}
    a{{color:#f0d17a;text-underline-offset:.2em}}
    a:focus-visible{{outline:2px solid #f0d17a;outline-offset:4px}}
    footer{{margin-top:2.5rem;padding-top:1rem;border-top:1px solid #1c2444}}
    footer nav{{display:flex;flex-wrap:wrap;gap:.5rem 1rem}}
  </style>
</head>
<body>
  <header><a href="./">GK Save 홈</a></header>
  <main>
    <h1>{title}</h1>
{body}  </main>
  <footer>{FOOTER_LINKS}</footer>
</body>
</html>
"""
        for slug, title, body in (
            ("privacy", "개인정보처리방침", _PRIVACY),
            ("terms", "이용약관", _TERMS),
        )
    }
