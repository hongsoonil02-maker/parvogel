import React, { useRef, useState, useEffect } from 'react';
import { useTranslation } from 'react-i18next';

function formatTime(seconds) {
  if (!Number.isFinite(seconds)) return '0:00';
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${String(s).padStart(2, '0')}`;
}

export default function AudioTestimonial({ tKey = 'audioTestimonial', audioUrl }) {
  const { t } = useTranslation();
  const T = (key, fallback) => t(`${tKey}.${key}`, fallback);
  const audioRef = useRef(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [progress, setProgress] = useState(0);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [isTranscriptOpen, setIsTranscriptOpen] = useState(false);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return undefined;

    const onTimeUpdate = () => {
      setCurrentTime(audio.currentTime);
      if (audio.duration) setProgress(audio.currentTime / audio.duration);
    };
    const onLoadedMetadata = () => setDuration(audio.duration);
    const onPlay = () => setIsPlaying(true);
    const onPause = () => setIsPlaying(false);
    const onEnded = () => {
      setIsPlaying(false);
      setProgress(0);
      setCurrentTime(0);
    };

    audio.addEventListener('timeupdate', onTimeUpdate);
    audio.addEventListener('loadedmetadata', onLoadedMetadata);
    audio.addEventListener('play', onPlay);
    audio.addEventListener('pause', onPause);
    audio.addEventListener('ended', onEnded);
    return () => {
      audio.removeEventListener('timeupdate', onTimeUpdate);
      audio.removeEventListener('loadedmetadata', onLoadedMetadata);
      audio.removeEventListener('play', onPlay);
      audio.removeEventListener('pause', onPause);
      audio.removeEventListener('ended', onEnded);
    };
  }, []);

  const togglePlay = () => {
    const audio = audioRef.current;
    if (!audio) return;
    if (audio.paused) audio.play().catch(() => {});
    else audio.pause();
  };

  const seek = (e) => {
    const audio = audioRef.current;
    if (!audio || !audio.duration) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const ratio = Math.min(Math.max((e.clientX - rect.left) / rect.width, 0), 1);
    audio.currentTime = ratio * audio.duration;
    setProgress(ratio);
  };

  return (
    <section
      aria-label={T('title', '"구토·복통으로 쓰러진 아기 강아지도 스스로 핥아먹고 빠르게 안정됩니다"')}
      className="bg-white text-slate-800 rounded-3xl p-5 sm:p-6 my-3 sm:my-4 border border-slate-200 shadow-lg hover:shadow-xl transition-all"
    >
      <audio ref={audioRef} src={audioUrl} preload="metadata" />
      <div className="flex flex-col md:flex-row items-center justify-between gap-6">
        <div className="space-y-2 text-center md:text-start">
          <span className="px-3.5 py-1.5 bg-indigo-100 text-indigo-800 text-xs font-bold rounded-full border border-indigo-200 inline-block">
            {T('tag', '🎙️ 현장 수의사 임상 녹음 인터뷰')}
          </span>
          <h4 className="text-xl sm:text-2xl font-black text-slate-900 mt-2 break-keep">
            {T('title', '"구토·복통으로 쓰러진 아기 강아지도 스스로 핥아먹고 빠르게 안정됩니다"')}
          </h4>
          <p className="text-sm sm:text-base text-slate-700 font-medium break-keep">
            {T('sub', '하남 사랑동물병원 김동준 원장님 실제 임상 관찰 통화 녹음')}
          </p>
        </div>

        <div
          aria-live="polite"
          className="bg-slate-50 p-4 sm:p-5 rounded-2xl border border-slate-200/90 w-full md:w-80 flex flex-col items-center gap-3 shadow-inner"
        >
          <div className="flex items-center gap-3 w-full">
            <button
              type="button"
              onClick={togglePlay}
              aria-label={isPlaying ? t('a11y.pauseAudio', '음성 인터뷰 일시정지') : t('a11y.playAudio', '음성 인터뷰 재생')}
              className="w-12 h-12 bg-primary-600 hover:bg-primary-700 text-white rounded-full flex items-center justify-center font-bold text-xl shadow-md transition-transform active:scale-95 shrink-0 focus:outline-none focus:ring-2 focus:ring-primary-400"
            >
              <span aria-hidden="true">{isPlaying ? '⏸' : '▶'}</span>
            </button>
            <div className="flex-1 min-w-0">
              <div className="text-sm font-extrabold text-slate-900 truncate">
                {T('docName', '김동준 원장 (하남 사랑동물병원)')}
              </div>
              <div className="text-xs text-primary-700 font-bold">
                {T('docSub', '파보겔 반려견 임상 오디오 리포트')}
              </div>
              <div
                role="slider"
                aria-label={t('a11y.audioProgress', '오디오 재생 위치')}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.round(progress * 100)}
                aria-valuetext={`${formatTime(currentTime)} / ${formatTime(duration)}`}
                tabIndex={0}
                onClick={seek}
                onKeyDown={(e) => {
                  const audio = audioRef.current;
                  if (!audio || !audio.duration) return;
                  if (e.key === 'ArrowRight') { e.preventDefault(); audio.currentTime = Math.min(audio.duration, audio.currentTime + 5); }
                  else if (e.key === 'ArrowLeft') { e.preventDefault(); audio.currentTime = Math.max(0, audio.currentTime - 5); }
                  else if (e.key === 'Home') { e.preventDefault(); audio.currentTime = 0; }
                  else if (e.key === 'End') { e.preventDefault(); audio.currentTime = audio.duration; }
                  else if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); togglePlay(); }
                }}
                className="w-full bg-slate-200 h-2.5 rounded-full mt-1.5 overflow-hidden cursor-pointer"
              >
                <div className="h-full bg-primary-600" style={{ width: `${progress * 100}%` }} />
              </div>
              <div className="flex justify-between text-xs text-slate-600 mt-1 font-mono">
                <span>{formatTime(currentTime)}</span>
                <span>{formatTime(duration)}</span>
              </div>
            </div>
          </div>
          <p className="text-xs sm:text-sm text-slate-700 italic font-medium leading-relaxed break-keep">
            {T('quote', '"주사기 투약 스트레스 없이 입에 톡 짜주면 잘 받아먹고 장 점막 코팅과 기력 회복 속도가 매우 뛰어납니다."')}
          </p>
          {/* 청각장애인·음소거 사용자용 오디오 핵심 대본 토글 (WCAG 1.2.1) */}
          <button
            type="button"
            onClick={() => setIsTranscriptOpen((prev) => !prev)}
            aria-expanded={isTranscriptOpen}
            aria-controls={`${tKey}-transcript`}
            className="w-full min-h-[40px] px-3 py-1.5 rounded-xl bg-white hover:bg-slate-100 border border-slate-200 text-xs font-bold text-slate-700 flex items-center justify-between transition-colors"
          >
            <span>{t('a11y.audioTranscriptToggle', '📝 육성 핵심 텍스트 요약 보기')}</span>
            <span aria-hidden="true">{isTranscriptOpen ? '▲' : '▼'}</span>
          </button>
          {isTranscriptOpen && (
            <div
              id={`${tKey}-transcript`}
              className="w-full p-3 rounded-xl bg-white border border-slate-200 text-xs text-slate-700 leading-relaxed text-start break-keep"
            >
              {T('transcript', '하남 사랑동물병원 김동준 원장님 통화 녹음 요약: 구토와 설사로 지친 어린 강아지도 주사기 강제 급여 없이 파보겔을 입가에 짜주면 스스로 잘 핥아먹으며, 장 점막 보호와 기력 회복 반응이 매우 빠릅니다.')}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
