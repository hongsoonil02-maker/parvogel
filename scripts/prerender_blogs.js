import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { getStoreUrl, isNaverStorePaused } from '../src/config/storeLinks.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const rootDir = path.resolve(__dirname, '..');
const distDir = path.resolve(rootDir, 'dist');
const postsPath = path.resolve(rootDir, 'src/data/posts.json');

function escapeHtml(str) {
  if (!str) return '';
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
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
  const buttons = [
    storeButton('카카오쇼핑 바로구매', getStoreUrl('kakaoStore'), true),
    storeButton('쿠팡 로켓배송', getStoreUrl('coupang')),
    storeButton('G마켓 공식몰', getStoreUrl('gmarket')),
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

  const blogListMetaTitle = '수의학 칼럼 & 회복 사례 | 파보겔(Parvogel) 공식몰';
  const blogListMetaDesc = '파보겔 학술자문단 수의사 칼럼 및 강아지·고양이·반려조 장 건강 안심 케어 사례 모음. 수의학적 원인 분석과 실전 응급 가이드.';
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

  let listHtml = baseHtmlWithoutMainSchema
    .replace(/<title>.*?<\/title>/i, `<title>${escapeHtml(blogListMetaTitle)}</title>`)
    .replace(/<meta\s+name="description"[\s\S]*?\/>/i, `<meta name="description" content="${escapeHtml(blogListMetaDesc)}" />`)
    .replace(/<link\s+rel="canonical"[^>]*\/>/i, `<link rel="canonical" href="${blogListUrl}" data-rh="true" />`)
    .replace(/<meta property="og:title" content=".*?" \/>/i, `<meta property="og:title" content="${escapeHtml(blogListMetaTitle)}" />`)
    .replace(/<meta\s+property="og:description"[\s\S]*?\/>/i, `<meta property="og:description" content="${escapeHtml(blogListMetaDesc)}" />`)
    .replace(/<meta property="og:url" content=".*?" \/>/i, `<meta property="og:url" content="${blogListUrl}" />`)
    .replace(/<meta name="twitter:title" content=".*?" \/>/i, `<meta name="twitter:title" content="${escapeHtml(blogListMetaTitle)}" />`)
    .replace(/<meta name="twitter:description" content=".*?" \/>/i, `<meta name="twitter:description" content="${escapeHtml(blogListMetaDesc)}" />`)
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

  fs.writeFileSync(path.resolve(blogListDir, 'index.html'), listHtml, 'utf-8');
  console.log(`[SEO Prerender] Generated: dist/blog/index.html`);

  // 2. 각 블로그 포스트 상세 정적 HTML 생성
  for (const post of posts) {
    const postDir = path.resolve(distDir, 'blog', post.id);
    fs.mkdirSync(postDir, { recursive: true });

    const postMetaTitle = `${post.title} | 파보겔 공식몰`;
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

    let postHtml = baseHtmlWithoutMainSchema
      .replace(/<title>.*?<\/title>/i, `<title>${escapeHtml(postMetaTitle)}</title>`)
      .replace(/<meta\s+name="description"[\s\S]*?\/>/i, `<meta name="description" content="${escapeHtml(postMetaDesc)}" />`)
      .replace(/<link\s+rel="canonical"[^>]*\/>/i, `<link rel="canonical" href="${postUrl}" data-rh="true" />`)
      .replace(/<meta property="og:title" content=".*?" \/>/i, `<meta property="og:title" content="${escapeHtml(postMetaTitle)}" />`)
      .replace(/<meta\s+property="og:description"[\s\S]*?\/>/i, `<meta property="og:description" content="${escapeHtml(postMetaDesc)}" />`)
      .replace(/<meta property="og:url" content=".*?" \/>/i, `<meta property="og:url" content="${postUrl}" />`)
      .replace(/<meta property="og:image" content=".*?" \/>/i, `<meta property="og:image" content="${escapeHtml(postImage)}" />`)
      .replace(/<meta property="og:type" content=".*?" \/>/i, `<meta property="og:type" content="article" />`)
      .replace(/<meta name="twitter:title" content=".*?" \/>/i, `<meta name="twitter:title" content="${escapeHtml(postMetaTitle)}" />`)
      .replace(/<meta name="twitter:description" content=".*?" \/>/i, `<meta name="twitter:description" content="${escapeHtml(postMetaDesc)}" />`)
      .replace(/<meta name="twitter:image" content=".*?" \/>/i, `<meta name="twitter:image" content="${escapeHtml(postImage)}" />`);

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

    fs.writeFileSync(path.resolve(postDir, 'index.html'), postHtml, 'utf-8');
    console.log(`[SEO Prerender] Generated: dist/blog/${post.id}/index.html`);
  }

  console.log('[SEO Prerender] All static HTML pages successfully generated! Google/Naver bot 100% indexing ready.');
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  prerender();
}
