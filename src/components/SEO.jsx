import React from 'react';
import { Helmet } from 'react-helmet-async';
import { useTranslation } from 'react-i18next';
import { SITE_URL, absoluteUrl } from '../config/site';
import { HOME_TITLE, HOME_DESCRIPTION, HOME_KEYWORDS } from '../config/seoMeta';

export default function SEO({ title, description, url, type = 'website', image, structuredData }) {
  const { t, i18n } = useTranslation();
  const isKorean = (i18n.language || 'ko').startsWith('ko');
  const homeUrl = `${SITE_URL}/`;
  // 홈 제목·설명은 index.html 정적 태그·scripts/prerender_blogs.js와 같은 단일 출처(src/config/seoMeta.js)를 쓴다.
  const defaultTitle = isKorean
    ? HOME_TITLE
    : `${t('nav.brandName', 'ParvoGel')} — ${t('heroV2.h1Line3', '0% Systemic Absorption Nano Shield Gel')}`;
  const defaultDescription = isKorean
    ? HOME_DESCRIPTION
    : t('footer.desc', 'ParvoGel 1-second pump home-care gel supplement for pets.');

  const seo = {
    title: title ? `${title} | 파보겔(Parvogel)` : defaultTitle,
    description: description || defaultDescription,
    url: url ? absoluteUrl(url) : homeUrl,
    image: image || absoluteUrl('/og-image.png'),
  };

  // Homepage Product/Organization/WebSite/HowTo/FAQPage JSON-LD is authored statically
  // in index.html (#parvogel-main-schema) as the single source of truth.
  const schema = structuredData;

  return (
    <Helmet>
      {/* Standard Meta Tags */}
      <title>{seo.title}</title>
      <meta name="description" content={seo.description} />
      <meta name="keywords" content={HOME_KEYWORDS} />
      <link rel="canonical" href={seo.url} />

      {/* Open Graph / Facebook */}
      <meta property="og:type" content={type} />
      <meta property="og:url" content={seo.url} />
      <meta property="og:title" content={seo.title} />
      <meta property="og:description" content={seo.description} />
      <meta property="og:image" content={seo.image} />
      <meta property="og:image:width" content="1200" />
      <meta property="og:image:height" content="630" />
      <meta property="og:image:alt" content="파보겔(Parvogel) — 강아지·고양이·앵무새 급성 설사·구토 1초 펌프 케어, 체내 흡수 0% 간·신장 부담 없음" />
      <meta property="og:site_name" content="파보겔 (Parvogel)" />
      <meta name="author" content="(주)한국아그로" />

      {/* Twitter */}
      <meta name="twitter:card" content="summary_large_image" />
      <meta name="twitter:url" content={seo.url} />
      <meta name="twitter:title" content={seo.title} />
      <meta name="twitter:description" content={seo.description} />
      <meta name="twitter:image" content={seo.image} />
      <meta name="twitter:image:alt" content="파보겔(Parvogel) — 강아지·고양이·앵무새 급성 설사·구토 1초 펌프 케어, 체내 흡수 0% 간·신장 부담 없음" />

      {/* Schema.org JSON-LD */}
      {schema && (
        <script type="application/ld+json">
          {JSON.stringify(schema)}
        </script>
      )}
    </Helmet>
  );
}
