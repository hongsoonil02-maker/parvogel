import React, { useState, useEffect } from 'react';
import { useTranslation } from 'react-i18next';

export default function GomiPoopStory() {
  const { t } = useTranslation();
  const [selectedAfterIdx, setSelectedAfterIdx] = useState(0);
  const [isChatModalOpen, setIsChatModalOpen] = useState(false);
  const [isZoomModalOpen, setIsZoomModalOpen] = useState(false);
  const [zoomImageSrc, setZoomImageSrc] = useState('');
  const [zoomImageTitle, setZoomImageTitle] = useState('');
  const [copiedShorts, setCopiedShorts] = useState(false);

  const SHORTS_URL = 'https://youtube.com/shorts/2vGdq9EbDwA?si=ukVhGir33kIiorQU';

  // ESC 키로 모달 닫기 (WCAG 키보드 접근성)
  useEffect(() => {
    if (!isChatModalOpen && !isZoomModalOpen) return;
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        setIsChatModalOpen(false);
        setIsZoomModalOpen(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isChatModalOpen, isZoomModalOpen]);

  const handleCopyShortsLink = () => {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(SHORTS_URL).then(() => {
        setCopiedShorts(true);
        setTimeout(() => setCopiedShorts(false), 2000);
      });
    } else {
      alert(`${t('gomiStory.copyFallback', '유튜브 숏츠 링크:')} ${SHORTS_URL}`);
    }
  };

  const afterImages = [
    {
      src: '/images/gomi/gomi_after_close.jpg',
      label: t('gomiStory.afterTab1', '포인트 1: 알맹이 형성'),
      desc: t('gomiStory.afterTab1Desc', '짙은 쑥색의 알맹이 대변과 흰색 요산이 또렷하게 분리된 모습')
    },
    {
      src: '/images/gomi/gomi_after_close2.jpg',
      label: t('gomiStory.afterTab2', '포인트 2: 단단한 또아리'),
      desc: t('gomiStory.afterTab2Desc', '굵고 탱탱하게 형태를 유지하며 배출된 건강한 정상 변')
    }
  ];

  const handleOpenZoom = (src, title) => {
    setZoomImageSrc(src);
    setZoomImageTitle(title);
    setIsZoomModalOpen(true);
  };

  return (
    <section
      id="gomi-story"
      aria-label={t('gomiStory.sectionAria', '대표 반려조 꼬미의 배변 회복 실화')}
      className="mt-0 mb-3 sm:mb-4 bg-gradient-to-b from-primary-50/60 via-white to-slate-50 rounded-2xl sm:rounded-3xl p-3 sm:p-5 lg:p-6 border border-primary-200/80 shadow-xl relative overflow-hidden"
    >
      <div className="absolute -top-16 -right-16 w-64 h-64 bg-primary-400/10 rounded-full blur-3xl pointer-events-none" aria-hidden="true" />
      <div className="absolute -bottom-16 -left-16 w-64 h-64 bg-primary-900/10 rounded-full blur-3xl pointer-events-none" aria-hidden="true" />

      {/* 헤더 섹션 */}
      <div className="text-center max-w-3xl mx-auto mb-3 sm:mb-4 relative z-10">
        <div className="inline-flex items-center gap-2 px-4 py-1.5 bg-gradient-to-r from-primary-100 to-primary-50 text-primary-950 text-xs sm:text-sm font-black rounded-full uppercase tracking-wider border border-primary-300 shadow-sm mb-3">
          <span className="text-base" aria-hidden="true">🦜</span>
          <span>{t('gomiStory.badge', "파보겔 대표 반려조 '꼬미'의 24시간 리얼 회복기")}</span>
        </div>
        <h2 className="text-2xl sm:text-3xl lg:text-4xl font-black text-slate-900 break-keep leading-snug">
          {t('gomiStory.titleLine1', '"새 안 키워본 사람은 몰라요!"')}<br className="hidden sm:inline" />
          <span className="bg-gradient-to-r from-primary-800 via-primary-600 to-primary-700 bg-clip-text text-transparent ms-1 sm:ms-2">
            {t('gomiStory.titleLine2', '물기가 번졌어도 알맹이가 잡히면 멎은 겁니다')}
          </span>
        </h2>
        <p className="text-sm sm:text-base text-slate-600 mt-2 break-keep max-w-2xl mx-auto leading-relaxed whitespace-pre-line">
          {t('gomiStory.subtitle', "새는 장이 짧아 급성 설사 시 24~48시간 만에 탈수로 급성 쇠약 위험에 처합니다.\n파보겔 홍대표가 앵무새 '꼬미'의 급성 설사를 직접 케어하며 기록한 리얼 배변 데이터와 조류 집사 필독 상식을 공개합니다.")}
        </p>
      </div>

      {/* 유튜브 숏츠 공식 영상 쇼케이스 */}
      <div className="mb-8 bg-gradient-to-br from-slate-900 via-primary-950 to-primary-900 text-white rounded-3xl p-5 sm:p-6 lg:p-8 border-2 border-primary-500/40 shadow-2xl relative overflow-hidden">
        <div className="absolute -top-24 -right-24 w-72 h-72 bg-primary-600/15 rounded-full blur-3xl pointer-events-none" aria-hidden="true" />
        <div className="absolute -bottom-24 -left-24 w-72 h-72 bg-primary-900/15 rounded-full blur-3xl pointer-events-none" aria-hidden="true" />

        <div className="relative z-10 flex flex-col lg:flex-row items-center gap-8 lg:gap-12">
          <div className="w-full max-w-[280px] sm:max-w-[300px] shrink-0 mx-auto">
            <div className="relative aspect-[9/16] w-full rounded-2xl overflow-hidden shadow-2xl border-2 border-primary-400/50 bg-black group">
              <iframe
                src="https://www.youtube-nocookie.com/embed/2vGdq9EbDwA?rel=0"
                title={t('gomiStory.iframeTitle', '앵무새 꼬미 파보겔 24시간 회복 기록 유튜브 숏츠')}
                loading="lazy"
                referrerPolicy="strict-origin-when-cross-origin"
                allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share; compute-pressure"
                allowFullScreen
                className="w-full h-full border-0"
              />
            </div>
            <div className="mt-3 flex items-center justify-between px-1 text-[11px] text-slate-300">
              <span className="flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-red-500 animate-ping motion-reduce:hidden" aria-hidden="true" />
                <span className="font-bold text-red-400">YouTube Shorts</span>
              </span>
              <span className="font-mono text-blue-300">ID: 2vGdq9EbDwA</span>
            </div>
          </div>

          <div className="flex-1 text-center lg:text-start space-y-4">
            <div className="flex flex-wrap items-center justify-center lg:justify-start gap-2">
              <span className="inline-flex items-center gap-1.5 px-3 py-1 bg-red-600 text-white text-xs font-black rounded-full uppercase tracking-wider shadow-sm">
                <svg className="w-3.5 h-3.5 fill-current" viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/>
                </svg>
                <span>{t('gomiStory.shortsBadge', 'YouTube Shorts 공식 직캠')}</span>
              </span>
              <span className="px-2.5 py-0.5 bg-blue-500/20 text-blue-200 border border-blue-400/40 text-[11px] font-bold rounded-full">
                {t('gomiStory.filmedBy', '홍효선 대표 직접 촬영·편집')}
              </span>
            </div>

            <h3 className="text-xl sm:text-2xl lg:text-3xl font-black text-white leading-snug break-keep">
              {t('gomiStory.shortsTitle', '"물설사로 쓰러졌던 꼬미가 파보겔 1방울로 살아난 24시간!"')}
            </h3>

            <p className="text-sm sm:text-base text-slate-200 leading-relaxed break-keep">
              {t('gomiStory.shortsDesc', '낙조(폐사) 위기였던 앵무새 꼬미에게 밤사이 파보겔 1방울을 투여한 뒤 다음 날 아침 단단한 알맹이 정상 변을 보고 밥그릇을 싹 비워내는 전 과정을 생생한 직캠 쇼츠로 담아 공개했습니다.')}
            </p>

            {/* 3대 핵심 체크 포인트 */}
            <div className="grid sm:grid-cols-3 gap-2.5 py-2 text-xs text-start">
              <div className="bg-slate-800/90 p-3 rounded-xl border border-slate-700">
                <div className="text-amber-300 font-bold mb-1">⚡ {t('gomiStory.cp1Title', '골든타임 1초 급여')}</div>
                <div className="text-slate-200 text-[11px]">{t('gomiStory.cp1Desc', '부리 끝에 1방울(0.1ml) 톡! 스트레스 없이 스스로 핥아먹음')}</div>
              </div>
              <div className="bg-slate-800/90 p-3 rounded-xl border border-slate-700">
                <div className="text-blue-300 font-bold mb-1">✨ {t('gomiStory.cp2Title', '24시간 만에 정상화')}</div>
                <div className="text-slate-200 text-[11px]">{t('gomiStory.cp2Desc', '지독했던 물설사 뚝 멎고 쑥색 둥근 알맹이 대변 완벽 형성')}</div>
              </div>
              <div className="bg-slate-800/90 p-3 rounded-xl border border-slate-700">
                <div className="text-sky-300 font-bold mb-1">💡 {t('gomiStory.cp3Title', '조류 집사 필독 상식')}</div>
                <div className="text-slate-200 text-[11px]">{t('gomiStory.cp3Desc', '신문지 물 번짐은 소변! 알맹이가 잡혀있다면 설사가 멎은 것')}</div>
              </div>
            </div>

            {/* 액션 버튼 그룹 */}
            <div className="pt-2 flex flex-wrap items-center justify-center lg:justify-start gap-3">
              <a
                href={SHORTS_URL}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-2 min-h-[44px] px-5 py-3 rounded-xl font-black text-sm bg-red-600 hover:bg-red-700 text-white shadow-lg transition-all"
              >
                <svg className="w-4 h-4 fill-current" viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/>
                </svg>
                <span>{t('gomiStory.openShortsBtn', '유튜브 숏츠 앱/새창으로 보기')}</span>
                <span className="text-xs" aria-hidden="true">↗</span>
              </a>

              <button
                type="button"
                onClick={handleCopyShortsLink}
                className="inline-flex items-center gap-1.5 min-h-[44px] px-4 py-3 rounded-xl font-bold text-xs sm:text-sm bg-slate-800 hover:bg-slate-700 text-slate-100 border border-slate-600 transition-all"
              >
                <span>{copiedShorts ? t('gomiStory.copiedBtn', '✅ 복사 완료!') : t('gomiStory.copyLinkBtn', '🔗 숏츠 링크 복사')}</span>
              </button>

              <a
                href="#gomi-chat-proof"
                className="inline-flex items-center gap-1 min-h-[44px] px-3 py-2 text-xs font-semibold text-blue-200 hover:text-white underline decoration-blue-400/50 underline-offset-4"
              >
                <span>{t('gomiStory.seeProofLink', '카톡 & 비포/애프터 사진 증거 보기 ↓')}</span>
              </a>
            </div>
          </div>
        </div>
      </div>

      {/* 2단 구성: 좌측 리얼 카톡 대화 / 우측 비포-애프터 실물 비교 */}
      <div id="gomi-chat-proof" className="grid lg:grid-cols-12 gap-8 lg:gap-10 items-start relative z-10 text-start">
        <div className="lg:col-span-5 bg-white/90 backdrop-blur rounded-2xl border border-slate-200 shadow-lg overflow-hidden flex flex-col">
          <div className="bg-[#a0c0d6] px-4 py-3 border-b border-[#8fb3ca] flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <div className="w-8 h-8 rounded-full bg-primary-600 text-white font-bold flex items-center justify-center text-xs shadow-inner shrink-0" aria-hidden="true">
                JH
              </div>
              <div className="min-w-0">
                <div className="text-xs font-bold text-slate-900 flex items-center gap-1 flex-wrap">
                  <span>Jessica Hong</span>
                  <span className="text-[10px] font-normal text-slate-700 bg-white/70 px-1.5 py-0.5 rounded">{t('gomiStory.chatRole', '파보겔 개발대표')}</span>
                </div>
                <div className="text-[10px] text-slate-700">{t('gomiStory.chatSubtitle', "반려조 '꼬미' 케어 리얼톡")}</div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setIsChatModalOpen(true)}
              className="min-h-[36px] text-[11px] font-semibold text-sky-900 bg-white/90 hover:bg-white px-2.5 py-1 rounded-md transition-colors shadow-xs flex items-center gap-1 shrink-0"
              title={t('gomiStory.origCaptureTitle', '실제 카톡 캡처 원본 보기')}
            >
              <span aria-hidden="true">📷</span>
              <span>{t('gomiStory.origCaptureBtn', '원본 캡처')}</span>
            </button>
          </div>

          <div className="bg-[#bacee0] p-4 space-y-3.5 text-xs sm:text-sm font-sans min-h-[360px] flex flex-col justify-start">
            <div className="text-center my-1">
              <span className="bg-black/25 text-white text-[10px] px-3 py-1 rounded-full font-medium">
                {t('gomiStory.chatDate', '2026년 9월 16일 오전 8:54 ~ 9:11')}
              </span>
            </div>

            <div className="flex items-start gap-2">
              <div className="w-8 h-8 rounded-full bg-slate-300 overflow-hidden flex-shrink-0 border border-white/50">
                <img src="/images/gomi/kakao_chat_proof.png" alt="Jessica Hong" className="w-full h-full object-cover" />
              </div>
              <div className="space-y-1 max-w-[80%]">
                <div className="text-[11px] text-slate-800 font-medium">Jessica Hong</div>
                <div className="bg-white p-2 rounded-2xl rounded-tl-none shadow-xs text-slate-800 space-y-1.5 border border-slate-100">
                  <div className="text-[11px] text-slate-600 bg-slate-50 p-1.5 rounded border border-slate-100 flex items-center gap-1">
                    <span aria-hidden="true">🖼️</span>
                    <span>{t('gomiStory.chatPhotoTag', '사진 2장')}</span>
                    <span className="font-bold text-amber-800">&quot;{t('gomiStory.chatPhotoTitle', '설사꼬미')}&quot;</span>
                  </div>
                  <p className="leading-snug">
                    {t('gomiStory.chatMsg1', '이게 멎은건데 ㅎㅎㅎ 이게 근데 나는 아는데.. 아빠가 보기에도 알겠나?')}
                  </p>
                </div>
                <div className="text-[10px] text-slate-700 text-end">09:09</div>
              </div>
            </div>

            <div className="flex items-start justify-end gap-2">
              <div className="space-y-1 max-w-[80%] text-end">
                <div className="bg-[#fee500] p-2.5 rounded-2xl rounded-tr-none shadow-xs text-slate-900 text-start leading-snug border border-[#f0d800]">
                  {t('gomiStory.chatMsg2', '잘 모르겠다. 제미나이(AI)한테 줘보고....')}
                </div>
                <div className="text-[10px] text-slate-700">09:10</div>
              </div>
            </div>

            <div className="flex items-start gap-2">
              <div className="w-8 h-8 rounded-full bg-slate-300 overflow-hidden flex-shrink-0 border border-white/50">
                <img src="/images/gomi/kakao_chat_proof.png" alt="Jessica Hong" className="w-full h-full object-cover" />
              </div>
              <div className="space-y-1 max-w-[80%]">
                <div className="text-[11px] text-slate-800 font-medium">Jessica Hong</div>
                <div className="bg-white p-2.5 rounded-2xl rounded-tl-none shadow-xs text-slate-800 leading-snug border border-slate-100">
                  {t('gomiStory.chatMsg3', '난 알아 ㅋ 새 안 키워본 사람은 모름')}
                </div>
                <div className="text-[10px] text-slate-700 text-end">09:10</div>
              </div>
            </div>

            <div className="flex items-start gap-2">
              <div className="w-8 h-8 rounded-full bg-slate-300 overflow-hidden flex-shrink-0 border border-white/50">
                <img src="/images/gomi/kakao_chat_proof.png" alt="Jessica Hong" className="w-full h-full object-cover" />
              </div>
              <div className="space-y-1 max-w-[85%]">
                <div className="text-[11px] text-slate-800 font-medium">Jessica Hong</div>
                <div className="bg-white p-2.5 rounded-2xl rounded-tl-none shadow-xs text-slate-800 leading-snug border border-slate-100 space-y-2">
                  <p>{t('gomiStory.chatMsg4', '이거 24시간 정상화 과정 유튜브 숏츠 직캠으로도 제작해서 올렸어! 🎬')}</p>
                  <a
                    href={SHORTS_URL}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 min-h-[36px] text-[11px] font-bold text-red-700 bg-red-50 hover:bg-red-100 px-2.5 py-1.5 rounded-lg border border-red-200 transition-colors"
                  >
                    <span>▶️ {t('gomiStory.chatShortsLink', '유튜브 숏츠 영상 보러가기')}</span>
                    <span className="text-[10px]" aria-hidden="true">↗</span>
                  </a>
                </div>
                <div className="text-[10px] text-slate-700 text-end">09:12</div>
              </div>
            </div>

            {/* AI 정밀 분석 콜아웃 */}
            <div className="mt-2 bg-gradient-to-r from-primary-900 via-primary-800 to-primary-950 text-white p-3 rounded-xl shadow-md text-xs">
              <div className="flex items-center gap-1.5 font-bold mb-1 flex-wrap">
                <span>🤖 {t('gomiStory.aiTitle', 'AI 수의생리학 정밀 판정')}</span>
                <span className="bg-amber-300 text-slate-950 text-[10px] px-1.5 py-0.5 rounded font-black">{t('gomiStory.aiBadge', '설사 완전 종료 확인')}</span>
              </div>
              <p className="text-primary-100 text-[11px] leading-relaxed">
                {t('gomiStory.aiBody', '"고체 대변이 둥글게 모양(형태)을 뭉쳐 내보내고 있으며 흰 요산이 정상 분리되었습니다. 신문지 테두리 수분은 정상적인 소변(다뇨) 배출일 뿐 설사가 아닙니다!"')}
              </p>
            </div>
          </div>
        </div>

        {/* 우측: 리얼 배변 비포 & 애프터 실물 비교 카드 */}
        <div className="lg:col-span-7 space-y-6">
          <div className="grid sm:grid-cols-2 gap-4 sm:gap-6">
            {/* BEFORE */}
            <div className="bg-white rounded-2xl border-2 border-red-200/80 shadow-md p-4 flex flex-col relative overflow-hidden group">
              <div className="absolute top-3 end-3 bg-red-100 text-red-800 text-[11px] font-black px-2.5 py-1 rounded-full border border-red-200">
                {t('gomiStory.beforeBadge', 'BEFORE · 설사')}
              </div>
              <div className="text-xs font-bold text-red-700 flex items-center gap-1 mb-2">
                <span aria-hidden="true">⚠️</span>
                <span>{t('gomiStory.beforeSub', '형태 붕괴 · 액상 물변')}</span>
              </div>

              <button
                type="button"
                onClick={() => handleOpenZoom('/images/gomi/gomi_before_close.jpg', t('gomiStory.beforeZoomTitle', 'BEFORE: 형태가 완전히 무너진 묽은 설사'))}
                aria-label={t('gomiStory.beforeZoomTitle', 'BEFORE: 형태가 완전히 무너진 묽은 설사 확대 보기')}
                className="w-full aspect-square rounded-xl overflow-hidden bg-slate-100 border border-slate-200 relative cursor-pointer group-hover:shadow-inner transition-shadow focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-600"
              >
                <img
                  src="/images/gomi/gomi_before_close.jpg"
                  alt={t('gomiStory.beforeAlt', '꼬미 설사 상태')}
                  loading="lazy"
                  className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                />
                <div className="absolute inset-0 bg-black/25 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center text-white text-xs font-bold gap-1 backdrop-blur-xs">
                  <span>🔍 {t('gomiStory.clickZoom', '클릭하여 확대')}</span>
                </div>
              </button>

              <div className="mt-3 text-xs text-slate-700 space-y-1.5 flex-1">
                <div className="font-bold text-slate-900">🚨 {t('gomiStory.beforeHeading', '장 점막 자극 & 흡수 장애')}</div>
                <p className="text-slate-600 text-[11px] leading-relaxed">
                  {t('gomiStory.beforeDesc', '고체 대변의 덩어리 형태가 전혀 잡히지 않고 겨자색 액체처럼 신문지에 넓게 스며든 상태입니다. 요산과 변이 뒤섞여 묽은 죽처럼 퍼져 있는 전형적인 조류 설사입니다.')}
                </p>
              </div>
            </div>

            {/* AFTER */}
            <div className="bg-white rounded-2xl border-2 border-primary-500 shadow-md p-4 flex flex-col relative overflow-hidden group">
              <div className="absolute top-3 end-3 bg-primary-100 text-primary-950 text-[11px] font-black px-2.5 py-1 rounded-full border border-primary-300">
                {t('gomiStory.afterBadge', 'AFTER · 회복 완벽')}
              </div>
              <div className="text-xs font-bold text-primary-700 flex items-center gap-1 mb-2">
                <span aria-hidden="true">✅</span>
                <span>{t('gomiStory.afterSub', '알맹이 형성 · 정상 대변')}</span>
              </div>

              <button
                type="button"
                onClick={() => handleOpenZoom(afterImages[selectedAfterIdx].src, t('gomiStory.afterZoomTitle', 'AFTER: 단단하게 모양을 잡고 나온 건강한 정상 변'))}
                aria-label={t('gomiStory.afterZoomTitle', 'AFTER: 건강한 정상 변 확대 보기')}
                className="w-full aspect-square rounded-xl overflow-hidden bg-slate-100 border border-primary-200 relative cursor-pointer group-hover:shadow-inner transition-shadow focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-600"
              >
                <img
                  src={afterImages[selectedAfterIdx].src}
                  alt={t('gomiStory.afterAlt', '꼬미 정상 변')}
                  loading="lazy"
                  className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                />
                <div className="absolute inset-0 bg-black/25 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center text-white text-xs font-bold gap-1 backdrop-blur-xs">
                  <span>🔍 {t('gomiStory.clickZoom', '클릭하여 확대')}</span>
                </div>
              </button>

              <div className="flex gap-1.5 mt-2">
                {afterImages.map((img, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => setSelectedAfterIdx(idx)}
                    aria-pressed={selectedAfterIdx === idx}
                    className={`flex-1 min-h-[36px] py-1.5 px-2 text-[11px] font-bold rounded-md transition-colors ${
                      selectedAfterIdx === idx
                        ? 'bg-primary-700 text-white'
                        : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                    }`}
                  >
                    {img.label}
                  </button>
                ))}
              </div>

              <div className="mt-3 text-xs text-slate-700 space-y-1.5 flex-1">
                <div className="font-bold text-primary-950">🔵 {t('gomiStory.afterHeading', '장벽 물리적 코팅 & 안정화')}</div>
                <p className="text-slate-600 text-[11px] leading-relaxed">
                  {t('gomiStory.afterDesc', '짙은 쑥색의 고체 대변이 동글동글하게 알맹이 형태를 완벽히 유지하고 있습니다. 위에 하얀 요산(Urate)이 분리되어 얹혔으며 신문지 테두리 수분은 정상 소변(다뇨)입니다.')}
                </p>
              </div>
            </div>
          </div>

          {/* 조류 집사를 위한 수의학적 3대 배변 상식 */}
          <div className="bg-gradient-to-br from-slate-900 via-primary-950 to-blue-950 text-white rounded-2xl p-5 sm:p-6 shadow-xl space-y-4 border border-blue-500/30">
            <div className="flex items-center justify-between gap-2 border-b border-blue-900/60 pb-3">
              <div className="flex items-center gap-2">
                <span className="text-xl" aria-hidden="true">💡</span>
                <h3 className="text-sm sm:text-base font-bold text-white">
                  {t('gomiStory.eduTitle', "초보 조류 집사가 꼭 알아야 할 '새 똥' 3요소")}
                </h3>
              </div>
              <span className="text-[11px] text-blue-200 font-medium shrink-0">{t('gomiStory.eduTag', '조류 소화생리학')}</span>
            </div>

            <div className="grid sm:grid-cols-3 gap-3 text-xs">
              <div className="bg-slate-800/80 p-3 rounded-xl border border-blue-900/40">
                <div className="text-blue-300 font-bold mb-1">{t('gomiStory.edu1Title', '1. 고체 대변')}</div>
                <p className="text-slate-200 text-[11px] leading-relaxed">
                  {t('gomiStory.edu1Desc', '음식물이 소화된 본체. 둥글거나 또아리 형태로 형태가 또렷이 뭉쳐 있어야 장이 건강한 것입니다.')}
                </p>
              </div>
              <div className="bg-slate-800/80 p-3 rounded-xl border border-blue-900/40">
                <div className="text-slate-100 font-bold mb-1">{t('gomiStory.edu2Title', '2. 흰색 요산')}</div>
                <p className="text-slate-200 text-[11px] leading-relaxed">
                  {t('gomiStory.edu2Desc', '신장에서 배출된 단백질 대사 노폐물. 크림색 캡 형태로 대변 위에 분리되어 얹히는 게 정상입니다.')}
                </p>
              </div>
              <div className="bg-slate-800/80 p-3 rounded-xl border border-blue-900/40">
                <div className="text-sky-300 font-bold mb-1">{t('gomiStory.edu3Title', '3. 투명한 소변')}</div>
                <p className="text-slate-200 text-[11px] leading-relaxed">
                  {t('gomiStory.edu3Desc', '신문지가 젖는 투명한 물은 소변입니다. 물 섭취나 긴장에 의한 다뇨 현상일 뿐 설사가 아닙니다.')}
                </p>
              </div>
            </div>

            <div className="bg-primary-950/90 border border-primary-500/40 rounded-xl p-3 flex items-start gap-3">
              <span className="text-2xl" aria-hidden="true">🦜</span>
              <div className="text-xs">
                <span className="font-bold text-primary-200">{t('gomiStory.birdTipTitle', '조류·앵무새 파보겔 안심 급여법:')}</span>
                <p className="text-primary-100 text-[11px] mt-0.5 leading-relaxed">
                  {t('gomiStory.birdTipDesc', '새는 매우 예민하여 주사기로 억지로 먹이면 기도 흡인(질식) 위험이 있습니다. 파보겔은 부리 끝에 1~2방울(0.1~0.2ml) 톡 묻혀주면 아이가 혀로 핥아먹어 스트레스 없이 1초 만에 장 점막을 코팅할 수 있습니다.')}
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* 카톡 원본 캡처 모달 */}
      {isChatModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={t('gomiStory.chatModalTitle', '실제 카카오톡 대화 캡처 원본')}
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
          onClick={() => setIsChatModalOpen(false)}
        >
          <div
            className="bg-white rounded-2xl max-w-md w-full overflow-hidden shadow-2xl relative"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="p-4 bg-slate-900 text-white flex items-center justify-between">
              <div className="font-bold text-sm flex items-center gap-2">
                <span>📱 {t('gomiStory.chatModalTitle', '실제 카카오톡 대화 캡처 원본')}</span>
              </div>
              <button
                type="button"
                onClick={() => setIsChatModalOpen(false)}
                className="min-w-[36px] min-h-[36px] text-slate-300 hover:text-white text-lg font-bold px-2 rounded-lg"
                aria-label={t('common.close', '닫기')}
              >
                ✕
              </button>
            </div>
            <div className="p-4 bg-slate-100 max-h-[80vh] overflow-y-auto flex justify-center">
              <img
                src="/images/gomi/kakao_chat_proof.png"
                alt={t('gomiStory.chatModalTitle', '카톡 대화 캡처 원본')}
                className="w-full max-w-xs rounded-lg shadow-md border border-slate-300"
              />
            </div>
            <div className="p-3 bg-slate-50 border-t border-slate-200 text-center text-xs text-slate-600">
              {t('gomiStory.chatModalNote', '* 프라이버시 보호를 위해 일부 신문지 광고 텍스트는 정돈되었습니다.')}
            </div>
          </div>
        </div>
      )}

      {/* 변 사진 확대 모달 */}
      {isZoomModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={zoomImageTitle}
          className="fixed inset-0 z-50 bg-black/85 backdrop-blur-sm flex items-center justify-center p-4"
          onClick={() => setIsZoomModalOpen(false)}
        >
          <div
            className="bg-white rounded-2xl max-w-lg w-full overflow-hidden shadow-2xl relative"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="p-4 bg-slate-900 text-white flex items-center justify-between gap-2">
              <div className="font-bold text-sm">{zoomImageTitle}</div>
              <button
                type="button"
                onClick={() => setIsZoomModalOpen(false)}
                className="min-w-[36px] min-h-[36px] text-slate-300 hover:text-white text-lg font-bold px-2 rounded-lg shrink-0"
                aria-label={t('common.close', '닫기')}
              >
                ✕
              </button>
            </div>
            <div className="p-4 bg-slate-950 flex justify-center">
              <img
                src={zoomImageSrc}
                alt={zoomImageTitle}
                className="w-full max-h-[70vh] object-contain rounded-lg shadow-md"
              />
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
