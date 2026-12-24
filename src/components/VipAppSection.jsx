import React from 'react'
import { useTranslation } from 'react-i18next'
import { VIP_APP_URL, VIP_APP_PLAY_URL } from '../config/storeLinks'
import { trackCTAClick } from '../utils/kakaoPixel'

/**
 * 파보겔 펫케어 VIP 앱 안내 섹션 (공식 채널 안내 바로 아래)
 * - Google Play 정식 앱(kr.parvogel.vip) 다운로드 배지 + iOS/PC용 웹앱 대체 링크
 * - 앱 설치가 어려운 환경에서도 같은 기능을 웹으로 쓸 수 있게 두 경로를 함께 노출
 */
export default function VipAppSection() {
    const { t } = useTranslation()

    const benefits = [
        {
            icon: '🎟️',
            title: t('vipApp.f1Title', '10칸 VIP 스탬프 · 재구매 할인 쿠폰'),
            desc: t('vipApp.f1Desc', '매일 급여 체크(+1)와 공식몰 구매 인증(+1)으로 스탬프를 모아 재구매 할인 쿠폰으로 교환합니다.'),
        },
        {
            icon: '🧮',
            title: t('vipApp.f2Title', 'AI 맞춤 급여량 안내'),
            desc: t('vipApp.f2Desc', '반려동물 종류·체중·나이·컨디션을 입력하면 1초 펌프 권장 급여량과 케어 팁을 바로 안내합니다.'),
        },
        {
            icon: '📺',
            title: t('vipApp.f3Title', '펫TV 쇼츠 · 펫포인트 리워드'),
            desc: t('vipApp.f3Desc', '파보겔 공식 케어 쇼츠를 보고 공유하면 매일 펫포인트가 쌓이고, 스탬프로도 바꿀 수 있습니다.'),
        },
    ]

    return (
        <section id="vip-app" className="py-10 sm:py-14 bg-gradient-to-b from-white via-teal-50/40 to-white">
            <div className="section-container">
                <div className="max-w-4xl mx-auto rounded-3xl border border-teal-200/80 bg-white p-5 sm:p-8 shadow-[0_18px_40px_rgba(15,118,110,0.08)]">
                    <div className="flex flex-col sm:flex-row sm:items-center gap-6 sm:gap-8">
                        {/* 좌: 앱 소개 */}
                        <div className="flex-1 min-w-0">
                            <p className="text-xs font-extrabold text-teal-700 uppercase tracking-wider mb-1.5">
                                {t('vipApp.eyebrow', 'Official PetCare App')}
                            </p>
                            <h2 className="text-xl sm:text-2xl font-black text-slate-900 mb-2 break-keep">
                                {t('vipApp.title', '파보겔 펫케어 VIP 앱 — 재구매 쿠폰과 급여 기록을 한곳에')}
                            </h2>
                            <p className="text-sm text-slate-700 leading-relaxed break-keep mb-4">
                                {t(
                                    'vipApp.desc',
                                    '(주)한국아그로 공식 보호자 전용 앱입니다. 매일의 장 건강 급여를 기록하고, 우리 아이 체중에 맞는 급여량을 확인하고, 공식몰 구매 인증으로 재구매 할인 쿠폰을 받으세요.'
                                )}
                            </p>
                            <ul className="space-y-2.5">
                                {benefits.map((b) => (
                                    <li key={b.title} className="flex items-start gap-2.5">
                                        <span
                                            className="shrink-0 w-7 h-7 rounded-lg bg-teal-50 border border-teal-100 flex items-center justify-center text-sm"
                                            aria-hidden="true"
                                        >
                                            {b.icon}
                                        </span>
                                        <div className="min-w-0">
                                            <p className="text-sm font-extrabold text-slate-900 leading-snug break-keep">{b.title}</p>
                                            <p className="text-[13px] sm:text-sm text-slate-700 leading-relaxed break-keep">{b.desc}</p>
                                        </div>
                                    </li>
                                ))}
                            </ul>
                        </div>

                        {/* 우: 다운로드 배지 */}
                        <div className="sm:w-56 shrink-0 flex flex-col items-center gap-3 sm:border-l sm:border-slate-100 sm:pl-8">
                            <img
                                src={`${import.meta.env.BASE_URL}images/vip-app-icon.svg`}
                                alt={t('vipApp.iconAlt', '파보겔 펫케어 VIP 앱 아이콘')}
                                width="72"
                                height="72"
                                loading="lazy"
                                decoding="async"
                                className="w-16 h-16 sm:w-[72px] sm:h-[72px] rounded-2xl shadow-sm"
                            />
                            <a
                                href={VIP_APP_PLAY_URL}
                                target="_blank"
                                rel="noopener noreferrer"
                                aria-label={t('vipApp.playBadgeAlt', 'Google Play에서 파보겔 펫케어 VIP 앱 다운로드 (새 창)')}
                                onClick={() => trackCTAClick('vip_app_play', 'Google Play 앱 다운로드', 'vip_app_section', 'play_store')}
                                className="inline-flex items-center justify-center rounded-xl transition-transform transform hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-600 focus-visible:ring-offset-2"
                            >
                                <img
                                    src={`${import.meta.env.BASE_URL}images/play_badge_ko.png`}
                                    alt={t('vipApp.playBadgeAlt', 'Google Play에서 파보겔 펫케어 VIP 앱 다운로드 (새 창)')}
                                    width="155"
                                    height="60"
                                    loading="lazy"
                                    decoding="async"
                                    className="h-[54px] sm:h-[58px] w-auto"
                                />
                            </a>
                            <a
                                href={VIP_APP_URL}
                                target="_blank"
                                rel="noopener noreferrer"
                                onClick={() => trackCTAClick('vip_app_web', '웹에서 바로 쓰기', 'vip_app_section', 'vip_web_app')}
                                className="text-xs sm:text-[13px] font-bold text-teal-800 underline underline-offset-2 hover:text-teal-900"
                            >
                                {t('vipApp.webCta', '설치 없이 웹에서 바로 쓰기')}
                            </a>
                            <a
                                href="/app/"
                                className="text-xs sm:text-[13px] font-semibold text-slate-600 underline underline-offset-2 hover:text-teal-900"
                            >
                                {t('vipApp.pageLink', '앱 소개 페이지 보기')}
                            </a>
                            <p className="text-xs text-slate-700 text-center leading-relaxed break-keep">
                                {t('vipApp.note', 'Android 정식 출시 · 아이폰·PC는 웹앱으로 이용할 수 있습니다')}
                            </p>
                        </div>
                    </div>
                </div>
            </div>
        </section>
    )
}
