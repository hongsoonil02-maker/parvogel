import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';

const animalKeys = [
  { id: 'puppy', icon: '🐶' },
  { id: 'cat', icon: '🐱' },
  { id: 'bird', icon: '🦜' },
  { id: 'hamster', icon: '🐹' },
  { id: 'salamander', icon: '🦎' }
];

export default function AnimalSelector() {
  const { t } = useTranslation();
  const [selectedId, setSelectedId] = useState('puppy');

  const animalData = {
    puppy: {
      tab: t('animalSelector.tabs.puppy', '강아지 (반려견)'),
      name: t('animalSelector.animals.puppy.name', '강아지 (아기 강아지/반려견)'),
      highlight: t('animalSelector.animals.puppy.highlight', '55일령 0.6kg 푸들 7일 회복 관찰! 파보·급성 설사 1초 펌프 응급 케어'),
      dosage: t('animalSelector.animals.puppy.dosage', '1회 1~2 펌프 (1초 입안 직투여, 1일 2~3회)'),
      effects: [
        t('animalSelector.animals.puppy.e1', '1-deoxinojirimycin & 특허균주 복합체의 장 점막 즉각 물리적 코팅'),
        t('animalSelector.animals.puppy.e2', '바이러스 및 병원성 독소 체외 흡착 배출로 구토·경련 급속 안정화'),
        t('animalSelector.animals.puppy.e3', '밥 한 입 못 먹던 아기 강아지의 식욕 3일 만에 완전 회복 관찰')
      ]
    },
    cat: {
      tab: t('animalSelector.tabs.cat', '고양이 (반려묘)'),
      name: t('animalSelector.animals.cat.name', '고양이 (아기 고양이/반려묘)'),
      highlight: t('animalSelector.animals.cat.highlight', '범백·급성 설사 고양이 주사기 스트레스 ZERO 1초 안심 케어'),
      dosage: t('animalSelector.animals.cat.dosage', '1회 1 펌프 (1초 구강 직투여, 1일 2회)'),
      effects: [
        t('animalSelector.animals.cat.e1', '초미세 몬모릴로나이트의 위장관 벽 보호 및 탈수 방지'),
        t('animalSelector.animals.cat.e2', '주사기 거부하는 예민한 고양이도 1초 펌프로 스트레스 제로 급여'),
        t('animalSelector.animals.cat.e3', '빠른 전해질 및 에너지 공급으로 활력 정상화')
      ]
    },
    bird: {
      tab: t('animalSelector.tabs.bird', '앵무새 (반려조)'),
      name: t('animalSelector.animals.bird.name', '앵무새·조류 (반려조)'),
      highlight: t('animalSelector.animals.bird.highlight', '[실제 사례] 앵무새 \'꼬미\' 급성 설사 24시간 정상화! 조류 안심 상비겔'),
      dosage: t('animalSelector.animals.bird.dosage', '1회 1~2방울 (0.1~0.2ml, 부리 끝 도포 또는 이유식/물에 희석, 1일 2회)'),
      effects: [
        t('animalSelector.animals.bird.e1', '조류의 짧은 소화기에 무리 없는 비흡수성 천연 몬모릴로나이트 장벽 물리적 코팅'),
        t('animalSelector.animals.bird.e2', '낙조(폐사) 위험 1순위 급성 설사 및 사료 곰팡이·세균 독소 즉각 배출'),
        t('animalSelector.animals.bird.e3', '주사기 스트레스 없이 부리 끝에 한 방울 톡 묻혀주는 안심 간편 급여')
      ]
    },
    hamster: {
      tab: t('animalSelector.tabs.hamster', '햄스터 (소동물)'),
      name: t('animalSelector.animals.hamster.name', '햄스터·소동물 (기니피그/친칠라)'),
      highlight: t('animalSelector.animals.hamster.highlight', '웻테일(급성 설사) 긴급 케어! 천연 미네랄로 장 점막 즉각 코팅 & 독소 배출'),
      dosage: t('animalSelector.animals.hamster.dosage', '1회 0.05~0.1ml (1~2방울, 미세 스포이드 입안 직투여 또는 급수기에 희석, 1일 2~3회)'),
      effects: [
        t('animalSelector.animals.hamster.e1', '체구가 작은 소동물의 장 상피세포에 무리 없는 비흡수성 천연 나노 미네랄 물리적 코팅'),
        t('animalSelector.animals.hamster.e2', '웻테일 유발 세균 독소 및 식이 이상 유해 독소 체외 강력 흡착 배출'),
        t('animalSelector.animals.hamster.e3', '미세 방울 급여로 급성 설사 시 치명적인 탈수 골든타임 방어')
      ]
    },
    salamander: {
      tab: t('animalSelector.tabs.salamander', '도롱뇽 (특수동물)'),
      name: t('animalSelector.animals.salamander.name', '도롱뇽·특수동물 (우파루파/파충·양서류)'),
      highlight: t('animalSelector.animals.salamander.highlight', '수질성·식이성 소화 장애 시 점막 안정화! 천연 성분으로 양서·파충류 안심 케어'),
      dosage: t('animalSelector.animals.salamander.dosage', '개체 크기에 따라 1회 1방울(0.05ml) 미세 급여 또는 사육 수조/먹이에 소량 코팅 급여'),
      effects: [
        t('animalSelector.animals.salamander.e1', '양서류 특유의 민감한 체내 점막과 소화기를 물리적으로 보호하는 천연 미네랄 방어막'),
        t('animalSelector.animals.salamander.e2', '수질 오염 및 먹이 이상으로 인한 소화관 내 유해 독소 신속 흡착 배출'),
        t('animalSelector.animals.salamander.e3', '독한 화학 약품/항생제 부담 없는 천연 바이오 미네랄로 특수동물 소화기 항상성 유지')
      ]
    }
  };

  const current = animalData[selectedId] || animalData.puppy;
  const currentIcon = animalKeys.find(a => a.id === selectedId)?.icon || '🐶';

  return (
    <section
      aria-label={t('animalSelector.sectionAria', '반려동물·특수동물 맞춤 급여 가이드')}
      className="bg-white text-slate-800 rounded-3xl p-5 sm:p-8 my-4 sm:my-6 border border-slate-200 shadow-xl"
    >
      <div className="text-center max-w-2xl mx-auto mb-5 sm:mb-6">
        <span className="inline-block px-3.5 py-1.5 bg-primary-100 text-primary-900 text-xs font-black rounded-full uppercase tracking-wider border border-primary-200">
          <span aria-hidden="true">🐾</span> {t('animalSelector.badge', '반려동물 · 특수동물 1초 맞춤 케어 가이드')}
        </span>
        <h3 className="text-2xl sm:text-3xl font-black text-slate-900 mt-3 break-keep leading-snug text-balance whitespace-pre-line">
          {t('animalSelector.heading', '강아지·고양이·앵무새·소동물까지\n파보겔(Parvogel) 하나로')}
        </h3>
        <p className="text-xs sm:text-sm text-slate-600 mt-1.5 break-keep">
          {t('animalSelector.subheading', '우리 아이 종류를 선택하시면 맞춤 권장 급여량과 장 점막 보호 포인트를 확인하실 수 있습니다.')}
        </p>
      </div>

      {/* 탭 버튼 목록 */}
      <div className="flex flex-wrap items-center justify-center gap-2 sm:gap-3 mb-5 sm:mb-6" role="tablist" aria-label={t('animalSelector.tablistAria', '반려동물 종류 선택')}>
        {animalKeys.map((item) => {
          const isSelected = selectedId === item.id;
          return (
            <button
              key={item.id}
              id={`animal-tab-${item.id}`}
              type="button"
              role="tab"
              aria-selected={isSelected}
              aria-controls="animal-guide-panel"
              onClick={() => setSelectedId(item.id)}
              className={`min-h-[44px] flex items-center gap-1.5 sm:gap-2 px-3.5 sm:px-4 py-2.5 rounded-2xl text-xs sm:text-sm font-bold transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 focus-visible:ring-offset-2 ${
                isSelected
                  ? 'bg-primary-700 text-white shadow-lg shadow-primary-700/30 scale-105 ring-2 ring-primary-400'
                  : 'bg-slate-100 text-slate-800 hover:bg-slate-200/90 border border-slate-200'
              }`}
            >
              <span className="text-base sm:text-lg" aria-hidden="true">{item.icon}</span>
              <span>{animalData[item.id].tab}</span>
            </button>
          );
        })}
      </div>

      {/* 디테일 카드 */}
      <div
        id="animal-guide-panel"
        role="tabpanel"
        aria-labelledby={`animal-tab-${selectedId}`}
        className="bg-slate-50/90 rounded-2xl p-5 sm:p-7 border border-slate-200/90 flex flex-col md:flex-row items-center justify-between gap-6 shadow-sm"
      >
        <div className="space-y-3 text-start w-full md:w-2/3">
          <div className="inline-block px-3 py-1 bg-primary-100 text-primary-900 text-xs font-bold rounded-lg border border-primary-200">
            ✓ {current.highlight}
          </div>
          <h4 className="text-xl font-extrabold text-slate-900 flex items-center gap-2">
            <span aria-hidden="true">{currentIcon}</span> {current.name} {t('animalSelector.guideTitle', '맞춤 급여 가이드')}
          </h4>
          <ul className="space-y-2 text-xs sm:text-sm text-slate-700">
            {current.effects.map((effect, idx) => (
              <li key={idx} className="flex items-start gap-2">
                <span className="text-blue-600 font-bold" aria-hidden="true">✔</span>
                <span>{effect}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="w-full md:w-1/3 bg-white p-5 rounded-2xl border border-blue-200 shadow-md text-center">
          <span className="text-[11px] text-blue-700 font-bold uppercase tracking-wider block">
            {t('animalSelector.dosageTag', '권장 급여 용량')}
          </span>
          <span className="text-sm sm:text-base font-black text-amber-800 block mt-1 break-keep">
            {current.dosage}
          </span>
          <span className="text-[11px] text-slate-600 block mt-2 break-keep">
            {t('animalSelector.notice', '* 1-deoxinojirimycin & 특허균주·나노 몬모릴로나이트 고농도 겔 포뮬러')}
          </span>
          {selectedId === 'bird' && (
            <div className="mt-3 pt-3 border-t border-slate-100">
              <button
                type="button"
                onClick={() => {
                  const el = document.getElementById('gomi-story');
                  if (el) el.scrollIntoView({ behavior: 'smooth' });
                }}
                className="w-full min-h-[44px] py-2 px-3 bg-gradient-to-r from-amber-600 to-emerald-700 text-white text-xs font-bold rounded-xl shadow hover:from-amber-700 hover:to-emerald-800 transition-all flex items-center justify-center gap-1"
              >
                <span><span aria-hidden="true">🦜</span> {t('animalSelector.gomiBtn', "실제 반려조 '꼬미'의 배변 회복 실화 보기")}</span>
                <span aria-hidden="true">→</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
