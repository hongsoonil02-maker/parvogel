import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import {
  getStoreUrl,
  isNaverStorePaused,
  OFFICIAL_STORES,
  VIP_APP_PLAY_URL,
  VIP_APP_URL,
} from '../src/config/storeLinks.js';
import {
  HOME_TITLE,
  HOME_DESCRIPTION,
  BLOG_LIST_TITLE,
  BLOG_LIST_DESCRIPTION,
  withBrandSuffix,
} from '../src/config/seoMeta.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const rootDir = path.resolve(__dirname, '..');
const distDir = path.resolve(rootDir, 'dist');
const postsPath = path.resolve(rootDir, 'src/data/posts.json');
const koLocalePath = path.resolve(rootDir, 'src/locales/ko/translation.json');

function escapeHtml(str) {
  if (!str) return '';
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function unescapeHtml(str) {
  return String(str)
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&amp;/g, '&');
}

/**
 * <head> 태그 교체 헬퍼 — 매칭이 정확히 1개일 때만 교체하고, 아니면 빌드를 실패시킨다.
 * index.html 마크업이 바뀌었을 때 서브페이지가 홈의 canonical·title·description을
 * 그대로 물려받은 채 조용히 배포되는 사고(네이버 색인 제외 원인)를 막는다.
 */
function replaceHeadTag(html, patternSource, replacement, label) {
  const matches = html.match(new RegExp(patternSource, 'gi'));
  if (!matches || matches.length !== 1) {
    throw new Error(`[SEO Prerender] <head> ${label} 교체 실패: 매칭 ${matches ? matches.length : 0}개 (정확히 1개여야 함)`);
  }
  return html.replace(new RegExp(patternSource, 'i'), () => replacement);
}

function applySeoHead(html, meta) {
  const esc = escapeHtml;
  let out = html;
  out = replaceHeadTag(out, '<title[^>]*>[\\s\\S]*?<\\/title>', `<title>${esc(meta.title)}</title>`, 'title');
  out = replaceHeadTag(
    out,
    '<meta\\s+[^>]*name=["\']description["\'][^>]*>',
    `<meta name="description" content="${esc(meta.description)}" data-rh="true" />`,
    'meta[name=description]'
  );
  out = replaceHeadTag(
    out,
    '<link\\s+[^>]*rel=["\']canonical["\'][^>]*>',
    `<link rel="canonical" href="${esc(meta.canonical)}" data-rh="true" />`,
    'link[rel=canonical]'
  );
  out = replaceHeadTag(
    out,
    '<meta\\s+[^>]*property=["\']og:title["\'][^>]*>',
    `<meta property="og:title" content="${esc(meta.ogTitle)}" data-rh="true" />`,
    'meta[property=og:title]'
  );
  out = replaceHeadTag(
    out,
    '<meta\\s+[^>]*property=["\']og:description["\'][^>]*>',
    `<meta property="og:description" content="${esc(meta.ogDescription)}" data-rh="true" />`,
    'meta[property=og:description]'
  );
  out = replaceHeadTag(
    out,
    '<meta\\s+[^>]*property=["\']og:url["\'][^>]*>',
    `<meta property="og:url" content="${esc(meta.ogUrl)}" data-rh="true" />`,
    'meta[property=og:url]'
  );
  out = replaceHeadTag(
    out,
    '<meta\\s+[^>]*property=["\']og:image["\'][^>]*>',
    `<meta property="og:image" content="${esc(meta.ogImage)}" data-rh="true" />`,
    'meta[property=og:image]'
  );
  out = replaceHeadTag(
    out,
    '<meta\\s+[^>]*property=["\']og:type["\'][^>]*>',
    `<meta property="og:type" content="${esc(meta.ogType)}" data-rh="true" />`,
    'meta[property=og:type]'
  );
  out = replaceHeadTag(
    out,
    '<meta\\s+[^>]*name=["\']twitter:title["\'][^>]*>',
    `<meta name="twitter:title" content="${esc(meta.twitterTitle)}" data-rh="true" />`,
    'meta[name=twitter:title]'
  );
  out = replaceHeadTag(
    out,
    '<meta\\s+[^>]*name=["\']twitter:url["\'][^>]*>',
    `<meta name="twitter:url" content="${esc(meta.ogUrl)}" data-rh="true" />`,
    'meta[name=twitter:url]'
  );
  out = replaceHeadTag(
    out,
    '<meta\\s+[^>]*name=["\']twitter:description["\'][^>]*>',
    `<meta name="twitter:description" content="${esc(meta.twitterDescription)}" data-rh="true" />`,
    'meta[name=twitter:description]'
  );
  out = replaceHeadTag(
    out,
    '<meta\\s+[^>]*name=["\']twitter:image["\'][^>]*>',
    `<meta name="twitter:image" content="${esc(meta.twitterImage)}" data-rh="true" />`,
    'meta[name=twitter:image]'
  );
  return out;
}

/** 프리렌더 결과물의 head가 의도한 값인지 검증한다(중복·누락·홈 값 잔존 방지). */
function assertSeoHead(html, expected, label) {
  const problems = [];
  const titleTags = html.match(/<title[^>]*>[\s\S]*?<\/title>/gi) || [];
  const titleText = titleTags.length === 1 ? unescapeHtml(titleTags[0].replace(/<\/?title[^>]*>/gi, '')) : null;
  if (titleTags.length !== 1) problems.push(`<title> ${titleTags.length}개`);
  else if (titleText !== expected.title) problems.push(`<title> 불일치: "${titleText}"`);

  const descTags = html.match(/<meta\s+[^>]*name=["']description["'][^>]*>/gi) || [];
  const descContent = descTags.length === 1 ? unescapeHtml((descTags[0].match(/content=["']([\s\S]*?)["']\s*(?:data-rh|\/?>)/i) || [])[1] || '') : null;
  if (descTags.length !== 1) problems.push(`meta description ${descTags.length}개`);
  else if (descContent !== expected.description) problems.push(`meta description 불일치: "${descContent}"`);

  const canonTags = html.match(/<link\s+[^>]*rel=["']canonical["'][^>]*>/gi) || [];
  const canonHref = canonTags.length === 1 ? (canonTags[0].match(/href=["']([^"']*)["']/i) || [])[1] : null;
  if (canonTags.length !== 1) problems.push(`link canonical ${canonTags.length}개`);
  else if (canonHref !== expected.canonical) problems.push(`link canonical 불일치: "${canonHref}"`);

  const ogUrlTags = html.match(/<meta\s+[^>]*property=["']og:url["'][^>]*>/gi) || [];
  const ogUrlValue = ogUrlTags.length === 1 ? (ogUrlTags[0].match(/content=["']([^"']*)["']/i) || [])[1] : null;
  if (ogUrlTags.length !== 1 || ogUrlValue !== expected.canonical) {
    problems.push(`og:url 불일치: ${ogUrlTags.length}개 "${ogUrlValue}"`);
  }
  const twUrlTags = html.match(/<meta\s+[^>]*name=["']twitter:url["'][^>]*>/gi) || [];
  const twUrlValue = twUrlTags.length === 1 ? (twUrlTags[0].match(/content=["']([^"']*)["']/i) || [])[1] : null;
  if (twUrlTags.length !== 1 || twUrlValue !== expected.canonical) {
    problems.push(`twitter:url 불일치: ${twUrlTags.length}개 "${twUrlValue}"`);
  }

  if (/noindex/i.test(html)) problems.push('noindex 포함');

  if (problems.length) {
    throw new Error(`[SEO Prerender] ${label} head 검증 실패 — ${problems.join(' / ')}`);
  }
}

/**
 * sitemap.xml 빌드 시 자동 생성.
 * - public/에 손으로 두지 않고 posts.json·공개 정적 페이지에서 매 빌드마다 만든다.
 * - 네이버 서치어드바이저 사이트맵 가이드의 표준 요소(loc·lastmod·changefreq·priority)만 사용.
 * - HTML 페이지가 아닌 geo_insights.json 같은 항목은 넣지 않는다.
 */
function buildSitemapXml(posts) {
  const SITE = 'https://parvogel.kr';
  const kstNow = new Date(Date.now() + 9 * 60 * 60 * 1000);
  const buildDate = kstNow.toISOString().slice(0, 10);
  const postDate = (p) => p.dateModified || p.date;
  const latestPostDate = posts
    .map(postDate)
    .filter(Boolean)
    .sort()
    .slice(-1)[0] || buildDate;

  const postPriority = {
    'puppy-parvo-recovery-case': '0.9',
    'puppy-acute-diarrhea-golden-time': '0.9',
    'dog-diarrhea-medicine-guide': '0.9',
    'ingredients-lineup': '0.7',
    'nanomontmorillonite': '0.7',
    'parrot-ggomi-recovery': '0.8',
    'bird-diarrhea-emergency-care': '0.8',
  };

  const entries = [
    { loc: `${SITE}/`, lastmod: buildDate, changefreq: 'daily', priority: '1.0' },
    { loc: `${SITE}/app/`, lastmod: buildDate, changefreq: 'monthly', priority: '0.8' },
    { loc: `${SITE}/app-privacy.html`, lastmod: buildDate, changefreq: 'yearly', priority: '0.3' },
    { loc: `${SITE}/policy/returns/`, lastmod: buildDate, changefreq: 'monthly', priority: '0.4' },
    { loc: `${SITE}/blog/`, lastmod: latestPostDate, changefreq: 'daily', priority: '0.9' },
    ...posts.map((p) => ({
      loc: `${SITE}/blog/${p.id}/`,
      lastmod: postDate(p),
      changefreq: 'weekly',
      priority: postPriority[p.id] || '0.8',
    })),
  ];

  const rows = entries
    .map(
      (e) =>
        `  <url>\n    <loc>${escapeHtml(e.loc)}</loc>\n    <lastmod>${escapeHtml(e.lastmod)}</lastmod>\n    <changefreq>${e.changefreq}</changefreq>\n    <priority>${e.priority}</priority>\n  </url>`
    )
    .join('\n');

  return {
    xml: `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${rows}\n</urlset>\n`,
    entries,
  };
}

function distFileForUrl(url) {
  const pathname = new URL(url).pathname;
  if (pathname.endsWith('/')) return path.resolve(distDir, `.${pathname}index.html`);
  return path.resolve(distDir, `.${pathname}`);
}

function writeSitemap(posts) {
  const { xml, entries } = buildSitemapXml(posts);
  const missing = entries.map((e) => e.loc).filter((loc) => !fs.existsSync(distFileForUrl(loc)));
  if (missing.length) {
    throw new Error(`[SEO Prerender] sitemap에 넣을 페이지의 산출물이 없습니다: ${missing.join(', ')}`);
  }
  const outPath = path.resolve(distDir, 'sitemap.xml');
  fs.writeFileSync(outPath, xml, 'utf-8');
  console.log(`[SEO Prerender] Generated: dist/sitemap.xml (${entries.length} URLs)`);
  return entries.length;
}

/**
 * 블로그 프리렌더 CTA 버튼.
 * 예전에는 스마트스토어 URL(parvogel 스마트스토어)이 하드코딩되어 있어
 * 스토어 주소·휴지 상태가 바뀌어도 정적 HTML에는 그대로 남았습니다.
 * 이제 storeLinks.js를 유일한 출처로 쓰고, 스마트스토어 휴지(2026-12-14~)는 자동으로 빠집니다.
 */
function storeButton(label, url, primary = false) {
  const style = primary
    ? 'display:inline-block; background:#0284c7; color:#ffffff; font-weight:800; padding:0.85rem 1.75rem; border-radius:0.75rem; text-decoration:none; box-shadow:0 4px 12px rgba(2,132,199,0.3);'
    : 'display:inline-block; background:#f8fafc; color:#0f172a; font-weight:700; padding:0.7rem 1.15rem; border-radius:0.75rem; text-decoration:none; border:1px solid #cbd5e1;';
  return `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer" style="${style}">${escapeHtml(label)}</a>`;
}

function buildStoreCtaHtml() {
  // 공식 판매처 6곳(2026-12-22 검증): 톡스토어(대표) + 쿠팡·G마켓·토스쇼핑·옥션·11번가
  // (네이버 스마트스토어는 2027-01-15 재오픈 전까지 제외)
  const buttons = [
    storeButton('톡스토어 바로구매', getStoreUrl('kakaoStore'), true),
    ...OFFICIAL_STORES
      .filter((store) => store.key !== 'kakaoStore')
      .map((store) => storeButton(store.name, getStoreUrl(store.key))),
    storeButton('파보겔 공식몰 parvogel.kr', 'https://parvogel.kr/'),
  ];
  if (!isNaverStorePaused()) {
    buttons.splice(1, 0, storeButton('네이버 스마트스토어', getStoreUrl('naver')));
  }
  return `<div style="display:flex; flex-wrap:wrap; align-items:center; justify-content:center; gap:0.5rem;">${buttons.join('')}</div>`;
}

function formatInlineMarkdown(escapedStr) {
  return escapedStr
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code style="background:#f1f5f9; padding:0.15rem 0.4rem; border-radius:0.25rem; font-size:0.9em;">$1</code>')
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer" style="color:#0284c7; text-decoration:underline; font-weight:600;">$1</a>');
}

function markdownToSimpleHtml(md) {
  if (!md) return '';
  // Strip any accidental embedded Schema.org JSON-LD blocks from body markdown
  const cleanedMd = md.replace(/<!--\s*Schema\.org\s*JSON-LD\s*-->[\s\S]*?```json[\s\S]*?```/gi, '');
  const lines = cleanedMd.split('\n');
  let html = '';
  let inTable = false;
  let tableHeaderDone = false;
  let inList = false;
  let inCodeBlock = false;

  const closeOpenBlocks = () => {
    if (inTable) {
      html += '\n</tbody></table></div>';
      inTable = false;
      tableHeaderDone = false;
    }
    if (inList) {
      html += '\n</ul>';
      inList = false;
    }
  };

  for (const line of lines) {
    const trimmed = line.trim();

    if (trimmed.startsWith('```')) {
      closeOpenBlocks();
      inCodeBlock = !inCodeBlock;
      continue;
    }
    if (inCodeBlock) continue;

    if (!trimmed) {
      closeOpenBlocks();
      continue;
    }

    // Markdown Table support
    if (trimmed.startsWith('|') && trimmed.endsWith('|')) {
      if (inList) {
        html += '\n</ul>';
        inList = false;
      }
      const cells = trimmed
        .slice(1, -1)
        .split('|')
        .map(c => c.trim());

      // Check if separator row (e.g. | :--- | :--- |)
      if (cells.every(c => /^:?-{2,}:?$/.test(c))) {
        continue;
      }

      if (!inTable) {
        inTable = true;
        tableHeaderDone = false;
        html += '\n<div style="overflow-x:auto; margin:1.5rem 0;"><table style="width:100%; border-collapse:collapse; font-size:0.95rem; border:1px solid #e2e8f0;">';
      }

      if (!tableHeaderDone) {
        html += '<thead><tr style="background:#f8fafc; border-bottom:2px solid #cbd5e1;">';
        for (const cell of cells) {
          html += `<th style="padding:0.75rem 1rem; text-align:left; font-weight:800; color:#0f172a; border:1px solid #e2e8f0;">${formatInlineMarkdown(escapeHtml(cell))}</th>`;
        }
        html += '</tr></thead><tbody>';
        tableHeaderDone = true;
      } else {
        html += '<tr style="border-bottom:1px solid #e2e8f0;">';
        for (const cell of cells) {
          html += `<td style="padding:0.75rem 1rem; color:#334155; border:1px solid #e2e8f0;">${formatInlineMarkdown(escapeHtml(cell))}</td>`;
        }
        html += '</tr>';
      }
      continue;
    }

    // Bullet List support
    if (trimmed.startsWith('- ') || trimmed.startsWith('• ')) {
      if (inTable) {
        html += '\n</tbody></table></div>';
        inTable = false;
        tableHeaderDone = false;
      }
      if (!inList) {
        inList = true;
        html += '\n<ul style="margin:1rem 0 1.25rem 1.25rem; padding-left:0.5rem; color:#334155; line-height:1.75;">';
      }
      const itemText = trimmed.slice(2).trim();
      html += `\n<li style="margin-bottom:0.4rem;">${formatInlineMarkdown(escapeHtml(itemText))}</li>`;
      continue;
    }

    closeOpenBlocks();

    if (trimmed.startsWith('### ')) {
      html += `\n<h3 style="font-size:1.4rem; font-weight:800; margin:1.5rem 0 0.5rem; color:#0f172a;">${formatInlineMarkdown(escapeHtml(trimmed.slice(4)))}</h3>`;
    } else if (trimmed.startsWith('## ')) {
      html += `\n<h2 style="font-size:1.7rem; font-weight:800; margin:2rem 0 0.8rem; color:#0f172a;">${formatInlineMarkdown(escapeHtml(trimmed.slice(3)))}</h2>`;
    } else if (trimmed.startsWith('# ')) {
      html += `\n<h1 style="font-size:2rem; font-weight:900; margin:2.2rem 0 1rem; color:#0f172a;">${formatInlineMarkdown(escapeHtml(trimmed.slice(2)))}</h1>`;
    } else if (trimmed.startsWith('> ')) {
      html += `\n<blockquote style="padding:0.85rem 1.1rem; border-left:4px solid #f59e0b; background:#fffbeb; color:#1e293b; margin:1rem 0; border-radius:0 0.5rem 0.5rem 0;">${formatInlineMarkdown(escapeHtml(trimmed.slice(2)))}</blockquote>`;
    } else if (trimmed.startsWith('---')) {
      html += `\n<hr style="margin:2rem 0; border:0; border-top:1px solid #e2e8f0;" />`;
    } else if (trimmed.startsWith('@[youtube]')) {
      const match = trimmed.match(/@\[youtube\]\((.*?)\)/);
      if (match) {
        html += `\n<div style="margin:1.5rem 0; text-align:center;"><iframe src="https://www.youtube-nocookie.com/embed/${match[1]}" width="320" height="568" frameborder="0" allowfullscreen title="YouTube Video"></iframe></div>`;
      }
    } else {
      const formatted = formatInlineMarkdown(escapeHtml(trimmed));
      html += `\n<p style="font-size:1.05rem; line-height:1.75; margin-bottom:1rem; color:#334155;">${formatted}</p>`;
    }
  }

  closeOpenBlocks();
  return html;
}

function readKoLocale() {
  try {
    return JSON.parse(fs.readFileSync(koLocalePath, 'utf-8'));
  } catch (err) {
    console.warn('[SEO Prerender] ko locale을 읽지 못했습니다. 홈 프리렌더는 기본 문구로 생성합니다.', err.message);
    return {};
  }
}

/**
 * 홈('/') 정적 본문.
 * 홈은 CSR이라 AI 크롤러(GPTBot·ClaudeBot·PerplexityBot 등)와 비JS 환경에서 본문이 168자만 보였습니다.
 * 블로그와 같은 방식으로 dist/index.html의 #root 안에 홈 핵심 정보(제품·용량별 가격·판매처·
 * 스마트스토어 휴지 안내·#vip-app·화면 FAQ 9문)를 정적 HTML로 심습니다.
 * JS가 실행되면 React가 #root를 그대로 대체하므로 화면 동작에는 영향이 없습니다.
 */
function buildHomeStaticBody(ko, posts) {
  const faq = ko.faq || {};
  const products = ko.products || {};
  const tech = ko.tech || {};
  const clinical = ko.clinical || {};
  const about = ko.about || {};

  const faqItems = [];
  for (let i = 1; i <= 9; i += 1) {
    const q = faq[`q${i}`];
    const a = faq[`a${i}`];
    if (q && a) faqItems.push({ q, a });
  }

  const priceRows = [
    ['파보겔 100ml (표준)', products.p1Price || '18,000원', '공식 상시 주력 제품'],
    ['파보겔 200ml (한정 재고)', products.p2Price || '30,000원', '보유 재고 소진 시 재생산 종료'],
    ['파보겔 500ml (한정 재고)', products.p3Price || '60,000원', '보유 재고 소진 시 재생산 종료'],
  ];

  // 공식 판매처 6곳 (2026-12-22 검증, storeLinks.js OFFICIAL_STORES와 동일 순서)
  const storeList = OFFICIAL_STORES.map((store) => [
    store.key === 'kakaoStore' ? '톡스토어 (카카오쇼핑)' : store.name,
    getStoreUrl(store.key),
  ]);

  const naverPaused = isNaverStorePaused();

  const priceTable = `<div style="overflow-x:auto; margin:1rem 0;"><table style="width:100%; border-collapse:collapse; font-size:0.95rem; border:1px solid #e2e8f0;">
      <thead><tr style="background:#f8fafc;"><th style="padding:0.7rem 1rem; text-align:left; border:1px solid #e2e8f0;">용량</th><th style="padding:0.7rem 1rem; text-align:left; border:1px solid #e2e8f0;">권장 소비자가</th><th style="padding:0.7rem 1rem; text-align:left; border:1px solid #e2e8f0;">비고</th></tr></thead>
      <tbody>${priceRows
        .map(
          (row) =>
            `<tr>${row
              .map(
                (cell) =>
                  `<td style="padding:0.7rem 1rem; border:1px solid #e2e8f0; color:#334155;">${escapeHtml(cell)}</td>`,
              )
              .join('')}</tr>`,
        )
        .join('')}</tbody>
    </table></div>`;

  const storeHtml = storeList
    .map(
      ([label, url]) =>
        `<li style="margin-bottom:0.4rem;"><a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer" style="color:#0284c7; font-weight:600;">${escapeHtml(label)}</a></li>`,
    )
    .join('');

  const naverNotice = naverPaused
    ? `<p style="margin:1rem 0; padding:0.9rem 1.1rem; background:#fff7ed; border:1px solid #fdba74; border-radius:0.75rem; color:#7c2d12; font-weight:600;">⏸️ 네이버 스마트스토어는 <strong>2027년 1월 15일 새 이름으로 재오픈 예정</strong>입니다. 현재는 쿠팡 로켓배송 · G마켓 공식몰 · 톡스토어(카카오쇼핑) · 토스쇼핑 · 옥션 · 11번가에서 정품을 구매하실 수 있습니다.</p>`
    : `<p style="margin:1rem 0; color:#334155;">네이버 스마트스토어에서도 정품을 구매하실 수 있습니다. <a href="${escapeHtml(getStoreUrl('naver'))}" target="_blank" rel="noopener noreferrer" style="color:#0284c7; font-weight:600;">네이버 스마트스토어 바로가기</a></p>`;

  const faqHtml = faqItems
    .map(
      ({ q, a }, idx) =>
        `<div style="margin-bottom:1.25rem;">
          <h3 style="font-size:1.05rem; font-weight:800; color:#0f172a; margin-bottom:0.4rem;">Q${idx + 1}. ${escapeHtml(q)}</h3>
          ${markdownToSimpleHtml(a)}
        </div>`,
    )
    .join('');

  return `
      <div id="root">
        <main id="static-home" style="max-width:900px; margin:2rem auto; padding:1.5rem; font-family:-apple-system,BlinkMacSystemFont,'Pretendard','Malgun Gothic',sans-serif; color:#0f172a;">
          <h1 style="font-size:2rem; font-weight:900; line-height:1.3; margin-bottom:1rem; word-break:keep-all;">파보겔(Parvogel) — 강아지·고양이·반려조 급성 설사·구토 1초 펌프 장 점막 케어 보조사료</h1>
          <p style="font-size:1.05rem; line-height:1.75; color:#334155;">파보겔은 (주)한국아그로가 제조·판매하는 반려동물용 보조사료입니다. 주성분은 초미세 나노 몬모릴로나이트로, 체내 흡수율 0%로 장 점막을 물리적으로 코팅하고 장내 유해 물질을 흡착해 대변과 함께 배출되도록 돕습니다. 새끼 강아지·고양이의 급성 묽은 변, 구토, 혈변, 파보장염 의심 상황에서 주사기 없이 1초 펌프로 급여할 수 있고, 간·신장 대사 부담이 없는 것이 일반 화학 지사제와 다릅니다. 앵무새·햄스터 같은 소동물과 특수동물에도 급여할 수 있습니다.</p>

          <h2 style="font-size:1.5rem; font-weight:800; margin:2rem 0 0.75rem;">파보겔 제품 정보</h2>
          <ul style="margin:0 0 1rem 1.2rem; padding-left:0.4rem; line-height:1.8; color:#334155;">
            <li>제품명: 파보겔 (Parvogel) · 카카오쇼핑(톡스토어) 정품</li>
            <li>분류: 동물용 보조사료 (의약품 아님)</li>
            <li>제조·판매원: (주)한국아그로 (대표 홍효선 · 사업자등록번호 312-86-14852 · 통신판매업 신고 2017-서울마포-1483)</li>
            <li>주원료: 초미세 나노 몬모릴로나이트 (체내 흡수율 0%)</li>
            <li>급여 단위: 1펌핑 ≒ 약 1ml, 체중 5kg 기준 1회 1~2펌프</li>
            <li>보관: 상온 1~30℃ · 제조일로부터 18개월</li>
            <li>고객센터: 02-6949-5708 (평일 09:00~18:00)</li>
          </ul>

          <h2 style="font-size:1.5rem; font-weight:800; margin:2rem 0 0.75rem;">용량과 가격</h2>
          ${priceTable}
          <p style="color:#475569; font-size:0.95rem;">100ml 표준 용량이 공식 상시 주력 제품입니다. 200ml·500ml 대용량은 보유 재고 소진 시 재생산이 종료됩니다.</p>

          <h2 style="font-size:1.5rem; font-weight:800; margin:2rem 0 0.75rem;">공식 판매처</h2>
          <ul style="margin:0 0 0.5rem 1.2rem; padding-left:0.4rem; line-height:1.8;">${storeHtml}</ul>
          ${naverNotice}
          <p style="color:#64748b; font-size:0.9rem;">비공식 셀러·중고 거래 제품은 정품 및 보관 상태를 보장할 수 없습니다. 위 공식 판매처에서 구매하세요.</p>

          <h2 style="font-size:1.5rem; font-weight:800; margin:2rem 0 0.75rem;">급여 방법</h2>
          <p style="font-size:1.05rem; line-height:1.75; color:#334155;">아이가 구토나 물설사로 지쳐 있을 때 입을 가볍게 벌리고 혀 뒤편이나 잇몸에 1~2회 펌핑해 묻혀 줍니다. 주사기 투약 스트레스 없이 스스로 핥아먹으며, 장 점막 코팅과 독소 흡착을 돕습니다. 동물병원 처방약과 병용할 때는 나노 몬모릴로나이트의 흡착 특성 때문에 투약 전후 1~2시간 간격을 두는 것을 권장합니다.</p>

          <h2 style="font-size:1.5rem; font-weight:800; margin:2rem 0 0.75rem;">기술력과 임상 데이터</h2>
          <p style="font-size:1.05rem; line-height:1.75; color:#334155;">${escapeHtml(tech.subtitle || '파보겔의 핵심 기술인 울트라파인 초미세공정이 기존 정장지사제 원료와 비교해 높은 흡착 성능을 보입니다.')}</p>
          <div style="overflow-x:auto; margin:1rem 0;"><table style="width:100%; border-collapse:collapse; font-size:0.95rem; border:1px solid #e2e8f0;">
            <thead><tr style="background:#f8fafc;">
              <th style="padding:0.7rem 1rem; text-align:left; border:1px solid #e2e8f0;">${escapeHtml(tech.colItem || '지표')}</th>
              <th style="padding:0.7rem 1rem; text-align:left; border:1px solid #e2e8f0;">${escapeHtml(tech.colGeneral || '파보겔 고순도 초미세 나노 몬모릴로나이트')}</th>
              <th style="padding:0.7rem 1rem; text-align:left; border:1px solid #e2e8f0;">${escapeHtml(tech.colLiqi || '약품등급 몬모릴로나이트')}</th>
              <th style="padding:0.7rem 1rem; text-align:left; border:1px solid #e2e8f0;">${escapeHtml(tech.colEffect || '일반 몬모릴로나이트')}</th>
            </tr></thead>
            <tbody>
              <tr><td style="padding:0.7rem 1rem; border:1px solid #e2e8f0;">${escapeHtml(tech.r1Item || '표면적 m²/g')}</td><td style="padding:0.7rem 1rem; border:1px solid #e2e8f0;">${escapeHtml(tech.r1General || '≥800')}</td><td style="padding:0.7rem 1rem; border:1px solid #e2e8f0;">${escapeHtml(tech.r1Liqi || '71 *')}</td><td style="padding:0.7rem 1rem; border:1px solid #e2e8f0;">${escapeHtml(tech.r1Effect || '≥100')}</td></tr>
              <tr><td style="padding:0.7rem 1rem; border:1px solid #e2e8f0;">${escapeHtml(tech.r2Item || '입자도 (um) D90')}</td><td style="padding:0.7rem 1rem; border:1px solid #e2e8f0;">${escapeHtml(tech.r2General || '≤6.5')}</td><td style="padding:0.7rem 1rem; border:1px solid #e2e8f0;">${escapeHtml(tech.r2Liqi || '≥200')}</td><td style="padding:0.7rem 1rem; border:1px solid #e2e8f0;">${escapeHtml(tech.r2Effect || '≥325')}</td></tr>
            </tbody>
          </table></div>
          <ul style="margin:0 0 1rem 1.2rem; padding-left:0.4rem; line-height:1.8; color:#334155;">
            <li>${escapeHtml(tech.t1Item || '곰팡이 독소(AFB1) 흡착')} — ${escapeHtml(`${tech.t1Cond || '100 ppm 농도 노출'} 조건에서 ${tech.t1Result || '98.5% 흡착 제거'}`)}</li>
            <li>${escapeHtml(tech.t2Item || '위내 산도 완충')} — ${escapeHtml(`${tech.t2Cond || 'pH 2.0 위산 환경'}에서 ${tech.t2Result || 'pH 4.5~5.5 유지'}`)}</li>
            <li>${escapeHtml(tech.t3Item || '임상 회복 속도')} — ${escapeHtml(`${tech.t3Cond || '파보 장염 환축 6,000례'} 관찰, ${tech.t3Result || '회복 단축에 도움'}`)}</li>
            <li>${escapeHtml(tech.t4Item || '바이러스 증식 억제')} — ${escapeHtml(`${tech.t4Cond || '바실러스 서브틸리스 병용'} 시 ${tech.t4Result || '증식 억제에 도움'}`)}</li>
          </ul>
          <p style="font-size:0.9rem; line-height:1.7; color:#64748b;">${escapeHtml(clinical.researchBasis || '경상국립대학교 수의과대학 이후장 교수 연구진 학술 연구 데이터 기반')} · ${escapeHtml(clinical.badge || '서울대·경상국립대 수의학 연구진 검증')} · ${escapeHtml(about.trust2 || 'HACCP 인증 시설 제조')}</p>
          <p style="font-size:0.85rem; line-height:1.7; color:#94a3b8;">* 수치는 시험 조건에서의 참고값이며 개체별 차이가 있을 수 있습니다. 파보겔은 보조사료로 질병 치료를 대체하지 않습니다.</p>

          <section id="vip-app" style="margin:2.5rem 0; padding:1.5rem; background:#f0fdfa; border:1px solid #99f6e4; border-radius:1.25rem;">
            <h2 style="font-size:1.5rem; font-weight:800; margin-bottom:0.6rem;">파보겔 펫케어 VIP 앱</h2>
            <p style="line-height:1.75; color:#334155;">(주)한국아그로 공식 보호자 전용 앱입니다. 10칸 VIP 스탬프와 재구매 할인 쿠폰, AI 맞춤 급여량 안내, 파보겔 펫TV 쇼츠·펫포인트 리워드, 공식 판매처 바로가기를 제공합니다.</p>
            <ul style="margin:0.75rem 0 0 1.2rem; padding-left:0.4rem; line-height:1.8;">
              <li><a href="${escapeHtml(VIP_APP_PLAY_URL)}" target="_blank" rel="noopener noreferrer" style="color:#0d9488; font-weight:600;">Android · Google Play에서 설치</a></li>
              <li><a href="${escapeHtml(VIP_APP_URL)}" target="_blank" rel="noopener noreferrer" style="color:#0d9488; font-weight:600;">iOS·PC 웹앱으로 바로 사용</a> (설치 없이 동일 기능)</li>
              <li><a href="/app/" style="color:#0d9488; font-weight:600;">파보겔 펫케어 VIP 앱 소개 페이지</a> (기능·설치 안내)</li>
            </ul>
          </section>

          <h2 style="font-size:1.5rem; font-weight:800; margin:2rem 0 0.75rem;">자주 묻는 질문 (FAQ)</h2>
          ${faqHtml}

          <h2 style="font-size:1.5rem; font-weight:800; margin:2rem 0 0.75rem;">수의학 칼럼 &amp; 회복 사례</h2>
          <ul style="margin:0 0 1rem 1.2rem; padding-left:0.4rem; line-height:1.8;">
            <li><a href="/blog/" style="color:#0284c7; font-weight:600;">수의학 칼럼 &amp; 회복 사례 전체 보기</a></li>
            ${posts.map((p) => `<li><a href="/blog/${escapeHtml(p.id)}/" style="color:#0284c7;">${escapeHtml(p.title)}</a></li>`).join('')}
          </ul>

          <p style="margin-top:2rem; padding-top:1rem; border-top:1px solid #e2e8f0; color:#64748b; font-size:0.9rem; line-height:1.7;">
            (주)한국아그로 · 서울특별시 마포구 큰우물로 75 1506호 (도화동, 성지빌딩) · 고객센터 02-6949-5708 · 이메일 name_hyosun@naver.com · <a href="/policy/returns/" style="color:#0284c7; font-weight:600;">반품·환불 정책</a><br />
            파보겔은 동물용 보조사료이며 의약품이 아닙니다. 증상이 지속되거나 중증이면 수의사 진료를 받으세요.
          </p>
        </main>
      </div>
    `;
}

export function prerender() {
  if (!fs.existsSync(distDir)) {
    console.error('dist directory not found. Please run vite build first.');
    return;
  }

  const baseHtmlPath = path.resolve(distDir, 'index.html');
  if (!fs.existsSync(baseHtmlPath)) {
    console.error('dist/index.html not found.');
    return;
  }

  const baseHtml = fs.readFileSync(baseHtmlPath, 'utf-8');
  // Strip homepage-only Product/HowTo/FAQPage JSON-LD so blog pages only emit editorial schema
  const baseHtmlWithoutMainSchema = baseHtml.replace(
    /<script[^>]*type="application\/ld\+json"[^>]*>[\s\S]*?<\/script>/gi,
    ''
  );
  const posts = JSON.parse(fs.readFileSync(postsPath, 'utf-8'));

  const sharedOrgAndSiteNodes = [
    {
      "@type": "Organization",
      "@id": "https://parvogel.kr/#organization",
      "name": "(주)한국아그로",
      "url": "https://parvogel.kr/",
      "logo": "https://parvogel.kr/og-image.png",
      "contactPoint": {
        "@type": "ContactPoint",
        "telephone": "+82-2-6949-5708",
        "contactType": "customer service",
        "areaServed": "KR",
        "availableLanguage": ["Korean"]
      }
    },
    {
      "@type": "WebSite",
      "@id": "https://parvogel.kr/#website",
      "url": "https://parvogel.kr/",
      "name": "파보겔 공식 온라인 스토어",
      "publisher": {
        "@id": "https://parvogel.kr/#organization"
      },
      "inLanguage": "ko-KR"
    }
  ];

  console.log(`[SEO Prerender] Starting static HTML generation for ${posts.length} blog posts...`);

  // 1. 블로그 목록 페이지 dist/blog/index.html 생성
  const blogListDir = path.resolve(distDir, 'blog');
  fs.mkdirSync(blogListDir, { recursive: true });

  // 목록 페이지 title·description은 BlogList.jsx(CSR Helmet)와 같은 값(seoMeta.js)을 쓴다.
  const blogListMetaTitle = withBrandSuffix(BLOG_LIST_TITLE);
  const blogListMetaDesc = BLOG_LIST_DESCRIPTION;
  const blogListUrl = 'https://parvogel.kr/blog/';

  const blogListJsonLd = {
    "@context": "https://schema.org",
    "@graph": [
      ...sharedOrgAndSiteNodes,
      {
        "@type": "CollectionPage",
        "@id": `${blogListUrl}#collection`,
        "name": "수의학 칼럼 & 회복 사례",
        "description": blogListMetaDesc,
        "url": blogListUrl,
        "inLanguage": "ko-KR",
        "isPartOf": { "@id": "https://parvogel.kr/#website" }
      }
    ]
  };

  let listCardsHtml = posts.map(p => `
    <article style="background:#ffffff; border-radius:1rem; border:1px solid #e2e8f0; overflow:hidden; margin-bottom:1.5rem; padding:1.5rem;">
      <span style="display:inline-block; padding:0.25rem 0.75rem; background:#eff6ff; color:#1d4ed8; font-size:0.75rem; font-weight:700; border-radius:9999px; margin-bottom:0.5rem;">${escapeHtml(p.category || '전문 칼럼')}</span>
      <h2 style="font-size:1.35rem; font-weight:800; margin-bottom:0.5rem;"><a href="/blog/${p.id}/" style="color:#0f172a; text-decoration:none;">${escapeHtml(p.title)}</a></h2>
      <p style="color:#64748b; font-size:0.95rem; line-height:1.6; margin-bottom:1rem;">${escapeHtml(p.excerpt)}</p>
      <div style="font-size:0.8rem; color:#94a3b8;">${escapeHtml(p.date)} · ${escapeHtml(p.author || '파보겔 학술연구팀')}</div>
    </article>
  `).join('\n');

  const blogListOgImage = 'https://parvogel.kr/og-image.png';
  let listHtml = applySeoHead(baseHtmlWithoutMainSchema, {
    title: blogListMetaTitle,
    description: blogListMetaDesc,
    canonical: blogListUrl,
    ogTitle: blogListMetaTitle,
    ogDescription: blogListMetaDesc,
    ogUrl: blogListUrl,
    ogImage: blogListOgImage,
    ogType: 'website',
    twitterTitle: blogListMetaTitle,
    twitterDescription: blogListMetaDesc,
    twitterImage: blogListOgImage,
  });
  listHtml = listHtml
    .replace('</head>', `\n    <script id="blog-list-schema" type="application/ld+json" data-rh="true">\n    ${JSON.stringify(blogListJsonLd, null, 2)}\n    </script>\n</head>`)
    .replace('<div id="root"></div>', `
      <div id="root">
        <main style="max-width:860px; margin:2rem auto; padding:1.5rem; font-family:-apple-system,BlinkMacSystemFont,'Pretendard',sans-serif;">
          <header style="text-align:center; margin-bottom:2.5rem;">
            <a href="/" style="color:#1d4ed8; text-decoration:none; font-weight:700; font-size:0.9rem;">&larr; 파보겔 공식몰 메인으로 이동</a>
            <h1 style="font-size:2.25rem; font-weight:900; color:#0f172a; margin-top:1rem;">수의학 칼럼 &amp; 회복 사례</h1>
            <p style="color:#64748b; margin-top:0.5rem; font-size:1.1rem;">반려동물의 건강한 장 컨디션을 위한 수의학적 가이드</p>
          </header>
          <section>${listCardsHtml}</section>
        </main>
      </div>
    `);
  assertSeoHead(listHtml, { title: blogListMetaTitle, description: blogListMetaDesc, canonical: blogListUrl }, 'dist/blog/index.html');

  fs.writeFileSync(path.resolve(blogListDir, 'index.html'), listHtml, 'utf-8');
  console.log(`[SEO Prerender] Generated: dist/blog/index.html`);

  // 2. 각 블로그 포스트 상세 정적 HTML 생성
  for (const post of posts) {
    const postDir = path.resolve(distDir, 'blog', post.id);
    fs.mkdirSync(postDir, { recursive: true });

    // CSR(BlogPost.jsx → SEO.jsx)와 동일한 제목 규칙: `${post.title} | 파보겔(Parvogel)`
    const postMetaTitle = withBrandSuffix(post.title);
    const postMetaDesc = post.excerpt || '';
    const postUrl = `https://parvogel.kr/blog/${post.id}/`;
    const postImage = post.image ? (post.image.startsWith('http') ? post.image : `https://parvogel.kr${post.image}`) : 'https://parvogel.kr/og-image.png';

    const graphNodes = [
      ...sharedOrgAndSiteNodes,
      {
        "@type": ["Article", "MedicalWebPage"],
        "@id": `${postUrl}#article`,
        "headline": post.title,
        "description": post.excerpt,
        "image": [postImage],
        "datePublished": post.date,
        "dateModified": post.dateModified || post.date,
        "author": [{
          "@type": "Person",
          "name": post.author || "김동준 수의사 (하남 사랑동물병원 원장 / 파보겔 학술자문위원)"
        }],
        "reviewedBy": {
          "@type": "Organization",
          "@id": "https://parvogel.kr/#advisory",
          "name": "파보겔 수의학 학술자문단"
        },
        "publisher": {
          "@type": "Organization",
          "@id": "https://parvogel.kr/#organization",
          "name": "(주)한국아그로",
          "url": "https://parvogel.kr/",
          "logo": {
            "@type": "ImageObject",
            "url": "https://parvogel.kr/og-image.png"
          }
        },
        "mainEntityOfPage": {
          "@type": "WebPage",
          "@id": postUrl
        }
      }
    ];

    if (post.schema_json_ld) {
      graphNodes.push(post.schema_json_ld);
    }

    const articleJsonLd = {
      "@context": "https://schema.org",
      "@graph": graphNodes
    };

    const articleBodyHtml = markdownToSimpleHtml(post.content);

    let postHtml = applySeoHead(baseHtmlWithoutMainSchema, {
      title: postMetaTitle,
      description: postMetaDesc,
      canonical: postUrl,
      ogTitle: postMetaTitle,
      ogDescription: postMetaDesc,
      ogUrl: postUrl,
      ogImage: postImage,
      ogType: 'article',
      twitterTitle: postMetaTitle,
      twitterDescription: postMetaDesc,
      twitterImage: postImage,
    });

    const scriptInsert = `\n    <script id="geo-dynamic-schema" type="application/ld+json" data-rh="true">\n    ${JSON.stringify(articleJsonLd, null, 2)}\n    </script>\n</head>`;
    postHtml = postHtml.replace('</head>', scriptInsert);

    const injectedBody = `
      <div id="root">
        <main style="max-width:820px; margin:2rem auto; padding:1.5rem; font-family:-apple-system,BlinkMacSystemFont,'Pretendard',sans-serif;">
          <nav style="margin-bottom:1.5rem;">
            <a href="/blog/" style="color:#1d4ed8; text-decoration:none; font-weight:700; font-size:0.9rem;">&larr; 칼럼 목록으로 돌아가기</a>
            <span style="color:#cbd5e1; margin:0 0.5rem;">|</span>
            <a href="/" style="color:#475569; text-decoration:none; font-size:0.9rem;">파보겔 공식몰 메인</a>
          </nav>
          <header style="margin-bottom:2rem; border-bottom:1px solid #f1f5f9; padding-bottom:1.5rem;">
            <span style="display:inline-block; padding:0.25rem 0.75rem; background:#eff6ff; color:#1d4ed8; font-size:0.8rem; font-weight:800; border-radius:9999px; margin-bottom:0.75rem;">${escapeHtml(post.category || '전문 칼럼')}</span>
            <h1 style="font-size:2.2rem; font-weight:900; color:#0f172a; line-height:1.35; margin-bottom:0.75rem;">${escapeHtml(post.title)}</h1>
            <div style="font-size:0.9rem; color:#64748b;">
              <span>작성: <strong>${escapeHtml(post.author || '파보겔 연구팀')}</strong></span> · 
              <time datetime="${post.date}">${escapeHtml(post.date)}</time>
            </div>
          </header>
          <article style="font-size:1.05rem; line-height:1.8; color:#334155;">
            ${articleBodyHtml}
          </article>
          <div style="margin-top:3rem; padding:2rem; background:#f0f9ff; border:1px solid #bae6fd; border-radius:1.25rem; text-align:center;">
            <h4 style="font-size:1.35rem; font-weight:900; color:#0f172a; margin-bottom:0.5rem;">새벽 2시에도 당황하지 않는 1초 펌프 안심 케어</h4>
            <p style="color:#475569; margin-bottom:1.25rem;">주사기 실랑이 없이 간식처럼 냠냠 핥아먹는 천연 나노 몬모릴로나이트 겔, 파보겔</p>
            ${buildStoreCtaHtml()}
          </div>
        </main>
      </div>
    `;

    postHtml = postHtml.replace('<div id="root"></div>', injectedBody);
    assertSeoHead(postHtml, { title: postMetaTitle, description: postMetaDesc, canonical: postUrl }, `dist/blog/${post.id}/index.html`);

    fs.writeFileSync(path.resolve(postDir, 'index.html'), postHtml, 'utf-8');
    console.log(`[SEO Prerender] Generated: dist/blog/${post.id}/index.html`);
  }

  console.log('[SEO Prerender] All static HTML pages successfully generated! Google/Naver bot 100% indexing ready.');

  // 3. 홈('/') 프리렌더 — AI·비JS 크롤러가 보는 홈 본문을 실제 콘텐츠로 교체
  if (baseHtml.includes('<div id="root"></div>')) {
    const koLocale = readKoLocale();
    const homeHtml = baseHtml.replace('<div id="root"></div>', buildHomeStaticBody(koLocale, posts));
    assertSeoHead(homeHtml, { title: HOME_TITLE, description: HOME_DESCRIPTION, canonical: 'https://parvogel.kr/' }, 'dist/index.html');
    fs.writeFileSync(baseHtmlPath, homeHtml, 'utf-8');
    console.log('[SEO Prerender] Generated: dist/index.html (home static body)');
  } else {
    console.warn('[SEO Prerender] dist/index.html에 <div id="root"></div> 플레이스홀더가 없어 홈 프리렌더를 건너뜀니다.');
  }

  // 4. sitemap.xml — posts.json + 공개 정적 페이지에서 매 빌드마다 자동 생성
  writeSitemap(posts);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  prerender();
}
