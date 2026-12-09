import React from 'react';
import { Helmet } from 'react-helmet-async';
import { useTranslation } from 'react-i18next';
import { SITE_URL, absoluteUrl } from '../config/site';

const SUPPORTED_HREFLANGS = ['ko','en','ja','zh','es','fr','de','th','vi','ru','pt','ar','id','ms','tr'];

export default function SEO({ title, description, url, type = 'website', image, structuredData }) {
  const { t, i18n } = useTranslation();
  const isKorean = (i18n.language || 'ko').startsWith('ko');
  const siteUrl = SITE_URL;
  const defaultTitle = isKorean
    ? '파보겔(Parvogel) 공식몰 — 강아지·고양이 급성 묽은 변·파보장염 케어 1초 펌프 보조사료 | 한국아그로'
    : `${t('nav.brandName', 'ParvoGel')} — ${t('heroV2.h1Line3', '0% Systemic Absorption Nano Shield Gel')}`;
  const defaultDescription = isKorean
    ? '55일령 아기 강아지 실제 진료실 회복 관찰 기록. 강아지·고양이·앵무새(반려조) 급성 묽은 변·구토·혈변·소낭정체 시 1초 펌프/1방울로 장 점막 코팅 및 독소 흡착 배출을 돕는 보조사료. 카카오 쇼핑하기 · 쿠팡 로켓배송 · 네이버 스마트스토어 공식 배송.'
    : t('footer.desc', 'ParvoGel 1-second pump home-care gel supplement for pets.');

  const seo = {
    title: title ? `${title} | 파보겔(Parvogel)` : defaultTitle,
    description: description || defaultDescription,
    url: url ? absoluteUrl(url) : siteUrl,
    image: image || absoluteUrl('/og-image.png'),
  };

  // Homepage Product/Organization/WebSite/HowTo/FAQPage JSON-LD is authored statically
  // in index.html (#parvogel-main-schema) as the single source of truth.
  const schema = structuredData;

  // hreflang: generate ?lng= alternates + x-default (ko)
  const hreflangLinks = SUPPORTED_HREFLANGS.map((lng) => ({
    rel: 'alternate',
    hreflang: lng,
    href: lng === 'ko' ? siteUrl : `${siteUrl}?lng=${lng}`,
  }));
  const xDefaultHref = siteUrl;

  return (
    <Helmet>
      {/* Standard Meta Tags */}
      <title>{seo.title}</title>
      <meta name="description" content={seo.description} />
      <meta name="keywords" content="파보겔, parvogel, 강아지설사, 강아지장케어, 강아지묽은변, 고양이설사, 앵무새설사, 새설사, 반려조물설사, 조류낙조예방, 소낭정체, 파보장염, 1초펌프, 한국아그로" />
      <link rel="canonical" href={seo.url} />
      {hreflangLinks.map((l) => (
        <link key={l.hreflang} rel={l.rel} hrefLang={l.hreflang} href={l.href} />
      ))}
      <link rel="alternate" hrefLang="x-default" href={xDefaultHref} />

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
