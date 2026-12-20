import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  BookOpen,
  CheckCircle2,
  ChevronRight,
  FileWarning,
  ImagePlus,
  Laptop,
  LogOut,
  Menu,
  MessageCircle,
  Mic,
  PackageSearch,
  PanelLeftOpen,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  Send,
  Sparkles,
  Square,
  Trash2,
  User as UserIcon,
  Users,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { sahayakApi } from '../api/sahayakApi';
import { SahayakCosmicBackdrop, SahayakOrbEmblem } from '../components/sahayak/SahayakOrbEmblem';
import { SahayakSidebar } from '../components/sahayak/SahayakSidebar';
import { getUserInitials } from '../components/ui/ChangePasswordModal';
import { useToast } from '../context/ToastContext';
import type { UserPublic } from '../types/rule';
import type {
  AssistantLanguage,
  SahayakAttachment,
  SahayakConversationDetail,
  SahayakConversationSummary,
  SahayakMessage,
} from '../types/sahayak';

interface Props {
  user: UserPublic;
  onUserUpdated: (user: UserPublic) => void;
  onOpenChangePassword?: () => void;
  onLogout?: () => void;
}

interface PendingUpload {
  id: string;
  file: File;
  previewUrl: string;
  side: 'front' | 'back' | 'side';
}

interface PromptCardItem {
  title: string;
  description: string;
  prompt: string;
  icon: React.FC<{ className?: string }>;
}

const ACTIVE_CHAT_STORAGE_PREFIX = 'nyaya_sahayak_active_chat_';

const LANGUAGE_META: Record<
  AssistantLanguage,
  {
    code: AssistantLanguage;
    name: string;
    nativeName: string;
    speechLocale: string;
    brandSubtitle: string;
    statusBadge: string;
    heroGreeting: string;
    heroHighlight: string;
    heroSubtitle: string;
    heroPill: string;
    placeholder: string;
    micPrompt: string;
    micReady: string;
    micUnclear: string;
    micPermDenied: string;
    micUnsupported: string;
    voiceUnavailable: string;
    cards: PromptCardItem[];
  }
> = {
  en: {
    code: 'en',
    name: 'English',
    nativeName: 'English',
    speechLocale: 'en-IN',
    brandSubtitle: 'Legal Metrology & Label Verification Assistant',
    statusBadge: 'Assistant Ready',
    heroGreeting: "Hello! I'm ",
    heroHighlight: 'NYAYA SAHAYAK',
    heroSubtitle:
      'Ask questions about packaged commodity labels, MRP, net quantity, food declarations, and Legal Metrology rules.',
    heroPill: 'Type your question, upload a food packet image, or speak and review before sending.',
    placeholder: 'Ask NYAYA SAHAYAK in English, తెలుగు, हिन्दी, or Tenglish/Hinglish...',
    micPrompt: 'Recording audio… speak clearly, then click Stop.',
    micReady: 'Transcription ready — edit below if needed and click Send.',
    micUnclear: 'No speech detected. Tap the microphone and speak clearly, or type your question.',
    micPermDenied: 'Microphone permission denied. Allow microphone access in your browser or type your question.',
    micUnsupported: 'Speech recognition is unavailable in this browser. Please type your question below.',
    voiceUnavailable: 'Suitable voice playback unavailable for this language — full text answer is shown above.',
    cards: [
      {
        title: 'Explain NYAYA VISION',
        description: 'See how image scanning, OCR, and Legal Metrology rule checks work.',
        prompt: 'What is NYAYA VISION and how does the inspection workflow work?',
        icon: Laptop,
      },
      {
        title: 'Check a Food Packet Label',
        description: 'Learn which mandatory food & package details should appear.',
        prompt: 'What mandatory declarations should a packaged food packet label contain and how can I check one?',
        icon: PackageSearch,
      },
      {
        title: 'Explain MRP & Net Quantity',
        description: 'Understand price rules, weights, and consumer rights.',
        prompt: 'What is MRP and Net Quantity, and what if a seller charges more than MRP?',
        icon: Users,
      },
      {
        title: 'Legal Metrology Rules',
        description: 'Explore consumer-facing Legal Metrology declarations.',
        prompt: 'Explain the Legal Metrology Act, 2009 and Packaged Commodities Rules, 2011.',
        icon: BookOpen,
      },
    ],
  },
  te: {
    code: 'te',
    name: 'Telugu',
    nativeName: 'తెలుగు',
    speechLocale: 'te-IN',
    brandSubtitle: 'లీగల్ మెట్రాలజీ & లేబుల్ పరిశీలన సహాయకుడు',
    statusBadge: 'సహాయకుడు సిద్ధం',
    heroGreeting: 'నమస్కారం! నేను ',
    heroHighlight: 'NYAYA SAHAYAK',
    heroSubtitle:
      'ప్యాకేజ్డ్ వస్తువుల లేబుల్స్, MRP, నికర బరువు, ఆహార ప్రకటనలు మరియు Legal Metrology నియమాల గురించి అడగండి.',
    heroPill: 'ప్రశ్న టైప్ చేయండి, ప్యాకెట్ ఫోటో అప్‌లోడ్ చేయండి లేదా మాట్లాడి సరిచూసి పంపండి.',
    placeholder: 'NYAYA SAHAYAK ను తెలుగులో లేదా ఇంగ్లీష్‌లో అడగండి...',
    micPrompt: 'రికార్డింగ్ జరుగుతోంది… స్పష్టంగా మాట్లాడి Stop నొక్కండి.',
    micReady: 'మాట టైప్ అయింది — అవసరమైతే సరిచేసి Send నొక్కండి.',
    micUnclear: 'మాట స్పష్టంగా నమోదు కాలేదు. మైక్ నొక్కి మళ్ళీ ప్రయత్నించండి లేదా టైప్ చేయండి.',
    micPermDenied: 'మైక్రోఫోన్ అనుమతి నిరాకరించబడింది. బ్రౌజర్ సెట్టింగ్స్‌లో అనుమతి ఇవ్వండి లేదా టైప్ చేయండి.',
    micUnsupported: 'ఈ బ్రౌజర్‌లో వాయిస్ గుర్తింపు అందుబాటులో లేదు. దయచేసి క్రింద టైప్ చేయండి.',
    voiceUnavailable: 'ఈ భాషకు తగిన వాయిస్ ప్లేబ్యాక్ అందుబాటులో లేదు — పూర్తి సమాధానం పైన చదవండి.',
    cards: [
      {
        title: 'NYAYA VISION వివరణ',
        description: 'ఫోటో స్కానింగ్, OCR మరియు నియమాల తనిఖీ ఎలా జరుగుతుందో చూడండి.',
        prompt: 'NYAYA VISION అంటే ఏమిటి మరియు ఇది ఎలా పనిచేస్తుంది?',
        icon: Laptop,
      },
      {
        title: 'ఆహార ప్యాకెట్ తనిఖీ',
        description: 'ప్యాకెట్ పై తప్పనిసరిగా ఉండాల్సిన వివరాలను తెలుసుకోండి.',
        prompt: 'ప్యాకెట్ పై ఏ వివరాలు తప్పనిసరిగా ఉండాలి మరియు ఫోటో ద్వారా ఎలా తనిఖీ చేయవచ్చు?',
        icon: PackageSearch,
      },
      {
        title: 'MRP & Net Quantity',
        description: 'గరిష్ట ధర, బరువు మరియు వినియోగదారుల హక్కులు అర్థం చేసుకోండి.',
        prompt: 'MRP మరియు Net Quantity అంటే ఏమిటి? ఎక్కువ ధర అడిగితే ఏమి చేయాలి?',
        icon: Users,
      },
      {
        title: 'Legal Metrology నియమాలు',
        description: 'ప్యాకేజీ ప్రకటనలు మరియు చట్టపరమైన నిబంధనలు చూడండి.',
        prompt: 'Legal Metrology Act, 2009 మరియు Packaged Commodities Rules, 2011 వివరించండి.',
        icon: BookOpen,
      },
    ],
  },
  hi: {
    code: 'hi',
    name: 'Hindi',
    nativeName: 'हिन्दी',
    speechLocale: 'hi-IN',
    brandSubtitle: 'लीगल मेट्रोलॉजी व लेबल जांच सहायक',
    statusBadge: 'सहायक सक्रिय',
    heroGreeting: 'नमस्ते! मैं हूँ ',
    heroHighlight: 'NYAYA SAHAYAK',
    heroSubtitle:
      'पैकेज्ड वस्तुओं के लेबल, MRP, शुद्ध मात्रा, खाद्य घोषणाओं और Legal Metrology नियमों के बारे में पूछें।',
    heroPill: 'सवाल लिखें, खाद्य पैकेट की फोटो अपलोड करें या बोलकर जांचने के बाद भेजें।',
    placeholder: 'NYAYA SAHAYAK से हिन्दी या अंग्रेज़ी में पूछें...',
    micPrompt: 'रिकॉर्डिंग चल रही है… स्पष्ट बोलें और Stop दबाएँ।',
    micReady: 'रिकॉर्डिंग तैयार है — चाहें तो सुधार करें और Send दबाएँ।',
    micUnclear: 'आवाज़ स्पष्ट नहीं मिली। कृपया माइक दबाकर दोबारा बोलें या प्रश्न टाइप करें।',
    micPermDenied: 'माइक्रोफ़ोन अनुमति नहीं मिली। ब्राउज़र में अनुमति दें या अपना प्रश्न टाइप करें।',
    micUnsupported: 'इस ब्राउज़र में वॉइस इनपुट समर्थित नहीं है। कृपया नीचे टाइप करें।',
    voiceUnavailable: 'इस भाषा के लिए उपयुक्त वॉइस प्लेबैक उपलब्ध नहीं है — पूरा उत्तर ऊपर टेक्स्ट में है।',
    cards: [
      {
        title: 'NYAYA VISION समझें',
        description: 'जानें कि पैकेट स्कैन, OCR और नियम जांच कैसे होती है।',
        prompt: 'NYAYA VISION क्या है और इसकी जांच प्रक्रिया कैसे काम करती है?',
        icon: Laptop,
      },
      {
        title: 'खाद्य पैकेट जांचें',
        description: 'पैकेट लेबल पर जरूरी घोषणाओं की जानकारी देखें।',
        prompt: 'पैकेज्ड खाद्य उत्पाद के लेबल पर कौन-कौन सी अनिवार्य घोषणाएं होनी चाहिए?',
        icon: PackageSearch,
      },
      {
        title: 'MRP और Net Quantity',
        description: 'कीमत, वजन नियम और उपभोक्ता अधिकार समझें।',
        prompt: 'MRP और Net Quantity क्या है, और अधिक कीमत मांगने पर उपभोक्ता अधिकार क्या हैं?',
        icon: Users,
      },
      {
        title: 'Legal Metrology नियम',
        description: 'पैकेज्ड कमोडिटी नियमों की सरल जानकारी देखें।',
        prompt: 'Legal Metrology Act, 2009 और Packaged Commodities Rules, 2011 समझाएँ।',
        icon: BookOpen,
      },
    ],
  },
};

const formatVoiceDuration = (sec: number): string => {
  const mins = Math.floor(sec / 60);
  const rem = sec % 60;
  return `${String(mins).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
};

const renderInlineRichText = (text: string) => {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={idx} className="font-bold text-[#F2F5F8]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code
          key={idx}
          className="px-1.5 py-0.5 rounded bg-[#8DBBE8]/15 border border-[#8DBBE8]/30 text-[#8DBBE8] text-[12px] font-mono"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2 && !part.startsWith('**')) {
      return (
        <em key={idx} className="italic text-[#B9C9D9]">
          {part.slice(1, -1)}
        </em>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
};

const FormattedAssistantText: React.FC<{ content: string }> = ({ content }) => {
  const rawLines = (content || '').split('\n');
  const blocks: React.ReactNode[] = [];
  let idx = 0;

  while (idx < rawLines.length) {
    const line = rawLines[idx];
    const trimmed = line.trim();

    if (!trimmed) {
      blocks.push(<div key={`sp-${idx}`} className="h-2" />);
      idx += 1;
      continue;
    }

    // Group contiguous markdown table rows into a real responsive HTML table
    if (trimmed.startsWith('|') && trimmed.endsWith('|')) {
      const tableLines: string[] = [];
      while (idx < rawLines.length && rawLines[idx].trim().startsWith('|') && rawLines[idx].trim().endsWith('|')) {
        tableLines.push(rawLines[idx].trim());
        idx += 1;
      }
      const dataRows = tableLines
        .filter((row) => !/^\|[\s-:|]+\|$/.test(row))
        .map((row) =>
          row
            .slice(1, -1)
            .split('|')
            .map((cell) => cell.trim()),
        );
      if (dataRows.length > 0) {
        const [headerRow, ...bodyRows] = dataRows;
        blocks.push(
          <div key={`tbl-${idx}`} className="overflow-x-auto my-2 rounded-xl border border-[#8DBBE8]/25 bg-[#091224]/70">
            <table className="w-full text-left border-collapse text-xs sm:text-[13px] text-[#F2F5F8]">
              <thead>
                <tr className="bg-[#172B49]/80 border-b border-[#8DBBE8]/25">
                  {headerRow.map((cell, cIdx) => (
                    <th key={cIdx} className="px-3 py-2 font-bold text-[#8DBBE8] whitespace-nowrap">
                      {renderInlineRichText(cell)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {bodyRows.map((row, rIdx) => (
                  <tr key={rIdx} className="border-t border-[#8DBBE8]/15">
                    {row.map((cell, cIdx) => (
                      <td key={cIdx} className="px-3 py-2 align-top text-[#F2F5F8]/92">
                        {renderInlineRichText(cell)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>,
        );
      }
      continue;
    }

    if (/^#{1,3}\s+/.test(trimmed)) {
      const titleText = trimmed.replace(/^#{1,3}\s+/, '');
      blocks.push(
        <h3 key={`h-${idx}`} className="text-[15px] sm:text-base font-bold text-[#8DBBE8] pt-1">
          {renderInlineRichText(titleText)}
        </h3>,
      );
    } else if (trimmed.startsWith('> ')) {
      blocks.push(
        <div
          key={`bq-${idx}`}
          className="pl-3.5 border-l-2 border-[#8DBBE8] bg-[#8DBBE8]/12 py-2.5 pr-3 rounded-r-xl text-[13px] font-medium text-[#F2F5F8]"
        >
          {renderInlineRichText(trimmed.slice(2))}
        </div>,
      );
    } else if (/^\s{2,}[-*]\s+/.test(line)) {
      blocks.push(
        <div key={`sub-${idx}`} className="flex items-start gap-2.5 pl-6">
          <span className="mt-2.5 w-1.5 h-1.5 rounded-full border border-[#8DBBE8] shrink-0" />
          <div className="flex-1">{renderInlineRichText(line.trim().replace(/^[-*]\s+/, ''))}</div>
        </div>,
      );
    } else if (/^[-*]\s+/.test(trimmed)) {
      blocks.push(
        <div key={`ul-${idx}`} className="flex items-start gap-2.5 pl-1">
          <span className="mt-2.5 w-1.5 h-1.5 rounded-full bg-[#8DBBE8] shrink-0" />
          <div className="flex-1">{renderInlineRichText(trimmed.replace(/^[-*]\s+/, ''))}</div>
        </div>,
      );
    } else if (/^\d+\.\s+/.test(trimmed)) {
      const num = trimmed.match(/^(\d+\.)\s+/)?.[1];
      const rest = trimmed.replace(/^\d+\.\s+/, '');
      blocks.push(
        <div key={`ol-${idx}`} className="flex items-start gap-2.5 pl-1">
          <span className="font-bold text-[#8DBBE8] text-[13px] mt-0.5 shrink-0">{num}</span>
          <div className="flex-1">{renderInlineRichText(rest)}</div>
        </div>,
      );
    } else if (trimmed.startsWith('_') && trimmed.endsWith('_') && trimmed.length > 2) {
      blocks.push(
        <p key={`em-${idx}`} className="text-xs italic text-[#B9C9D9]/85 pt-1">
          {trimmed.slice(1, -1)}
        </p>,
      );
    } else {
      blocks.push(<p key={`p-${idx}`}>{renderInlineRichText(trimmed)}</p>);
    }
    idx += 1;
  }

  return <div className="space-y-2.5 text-[15px] sm:text-[15.5px] leading-[1.75] text-[#F2F5F8]/95 nv-sahayak-typography">{blocks}</div>;
};

export const NyayaSahayakPage: React.FC<Props> = ({
  user,
  onUserUpdated,
  onOpenChangePassword,
  onLogout,
}) => {
  const navigate = useNavigate();
  const toast = useToast();
  const [selectedLang, setSelectedLang] = useState<AssistantLanguage>(
    user.preferred_language || 'en',
  );

  const [voiceEnabled, setVoiceEnabled] = useState<boolean>(
    user.voice_output_enabled ?? true,
  );
  const [conversations, setConversations] = useState<SahayakConversationSummary[]>([]);
  const [activeChat, setActiveChat] = useState<SahayakConversationDetail | null>(null);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [loadingChat, setLoadingChat] = useState(false);

  const [inputText, setInputText] = useState('');
  const [pendingUploads, setPendingUploads] = useState<PendingUpload[]>([]);
  const [sending, setSending] = useState(false);
  const [sendingWithImages, setSendingWithImages] = useState(false);
  const [streamingText, setStreamingText] = useState<string>('');
  const [optimisticUserText, setOptimisticUserText] = useState<string | null>(null);
  const [sendError, setSendError] = useState<{
    message: string;
    retryText: string;
    retryMode: 'text' | 'voice';
    retryClientRequestId?: string;
  } | null>(null);
  const sendingRef = useRef<boolean>(false);
  const pendingUploadsRef = useRef<PendingUpload[]>([]);
  pendingUploadsRef.current = pendingUploads;

  // Voice Input (STT: IDLE -> RECORDING -> STOPPED -> TRANSCRIPTION_READY -> SUBMITTED)
  const [voiceState, setVoiceState] = useState<'IDLE' | 'RECORDING' | 'STOPPED' | 'TRANSCRIPTION_READY'>('IDLE');
  const [voiceDurationSec, setVoiceDurationSec] = useState(0);
  const [interimTranscript, setInterimTranscript] = useState('');
  const [micHint, setMicHint] = useState<string | null>(null);
  const isRecording = voiceState === 'RECORDING';
  const recognitionRef = useRef<any>(null);
  const voiceTimerRef = useRef<number | null>(null);
  const preRecordingTextRef = useRef<string>('');
  const finalVoiceChunksRef = useRef<string>('');
  const interimVoiceRef = useRef<string>('');
  const micCancelFlagRef = useRef<boolean>(false);

  // Voice Output (TTS)
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioObjectUrlsRef = useRef<Map<string, string>>(new Map());
  const spokenIdsRef = useRef<Set<string>>(new Set());
  const playbackNonceRef = useRef<number>(0);
  const [speakingMsgId, setSpeakingMsgId] = useState<string | null>(null);
  const [isPaused, setIsPaused] = useState(false);
  const [autoplayBlockedMsgId, setAutoplayBlockedMsgId] = useState<string | null>(null);
  const [ttsUnavailableMsgId, setTtsUnavailableMsgId] = useState<string | null>(null);
  const [loadingTtsMsgId, setLoadingTtsMsgId] = useState<string | null>(null);

  // Protected image blob cache
  const [protectedImgUrls, setProtectedImgUrls] = useState<Record<string, string>>({});
  const fetchedImgUrlsRef = useRef<Set<string>>(new Set());

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const composerRef = useRef<HTMLTextAreaElement | null>(null);
  const chatBottomRef = useRef<HTMLDivElement | null>(null);

  const activeStorageKey = `${ACTIVE_CHAT_STORAGE_PREFIX}${user.email.toLowerCase()}`;

  useEffect(() => {
    if (typeof user.voice_output_enabled === 'boolean') {
      setVoiceEnabled(user.voice_output_enabled);
    }
  }, [user.voice_output_enabled]);

  useEffect(() => {
    return () => {
      if (voiceTimerRef.current) {
        window.clearInterval(voiceTimerRef.current);
        voiceTimerRef.current = null;
      }
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {
          // ignore
        }
        recognitionRef.current = null;
      }
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
      if ('speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
      audioObjectUrlsRef.current.forEach((url) => URL.revokeObjectURL(url));
      audioObjectUrlsRef.current.clear();
      pendingUploadsRef.current.forEach((p) => URL.revokeObjectURL(p.previewUrl));
    };
  }, []);

  const stopAllSpeech = useCallback(() => {
    playbackNonceRef.current += 1;
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current = null;
    }
    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    setSpeakingMsgId(null);
    setIsPaused(false);
  }, []);

  const speakMessage = useCallback(
    async (msg: SahayakMessage, forceReplay = false) => {
      if (!msg.content.trim()) return;
      if (!forceReplay && spokenIdsRef.current.has(msg.message_id)) {
        return;
      }
      spokenIdsRef.current.add(msg.message_id);

      if (forceReplay && speakingMsgId === msg.message_id && audioRef.current) {
        if (audioRef.current.paused) {
          setIsPaused(false);
          try {
            await audioRef.current.play();
          } catch {
            setAutoplayBlockedMsgId(msg.message_id);
          }
          return;
        }
        audioRef.current.pause();
        setIsPaused(true);
        return;
      }

      stopAllSpeech();
      const myNonce = ++playbackNonceRef.current;
      setAutoplayBlockedMsgId(null);
      setLoadingTtsMsgId(msg.message_id);

      try {
        let objUrl = audioObjectUrlsRef.current.get(msg.message_id);
        if (!objUrl) {
          objUrl = await sahayakApi.fetchTtsBlobUrl(msg.content, msg.language);
          audioObjectUrlsRef.current.set(msg.message_id, objUrl);
        }
        if (playbackNonceRef.current !== myNonce) return;

        setTtsUnavailableMsgId((prev) => (prev === msg.message_id ? null : prev));
        const audio = new Audio(objUrl);
        audioRef.current = audio;
        setSpeakingMsgId(msg.message_id);
        setIsPaused(false);
        setLoadingTtsMsgId(null);

        audio.onended = () => {
          if (playbackNonceRef.current === myNonce) {
            setSpeakingMsgId(null);
            setIsPaused(false);
          }
        };
        audio.onerror = () => {
          if (playbackNonceRef.current === myNonce) {
            setSpeakingMsgId(null);
            setIsPaused(false);
          }
        };

        try {
          await audio.play();
        } catch {
          setSpeakingMsgId(null);
          setIsPaused(false);
          setAutoplayBlockedMsgId(msg.message_id);
        }
      } catch {
        setLoadingTtsMsgId(null);
        if ('speechSynthesis' in window && playbackNonceRef.current === myNonce) {
          const targetLocale = LANGUAGE_META[msg.language].speechLocale.toLowerCase();
          const targetPrefix = msg.language.toLowerCase();
          const voices = window.speechSynthesis.getVoices() || [];
          const matchingVoice = voices.find(
            (v) =>
              v.lang.toLowerCase() === targetLocale ||
              v.lang.toLowerCase().startsWith(`${targetPrefix}-`) ||
              v.lang.toLowerCase() === targetPrefix,
          );
          if (!matchingVoice) {
            // Never silently speak in an unrelated language if suitable voice is unavailable
            setTtsUnavailableMsgId(msg.message_id);
            return;
          }
          try {
            const cleanSpeakable = msg.content
              .split(/\n\s*(?:\*\*)?(?:Sources\s*&\s*Verification\s*Status|ఆధారాలు|संदर्भ)/i)[0]
              .replace(/[*_`#>|]/g, '')
              .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
              .trim();
            const utt = new SpeechSynthesisUtterance(cleanSpeakable);
            utt.voice = matchingVoice;
            utt.lang = matchingVoice.lang;
            setTtsUnavailableMsgId(null);
            setSpeakingMsgId(msg.message_id);
            utt.onend = () => {
              if (playbackNonceRef.current === myNonce) {
                setSpeakingMsgId(null);
                setIsPaused(false);
              }
            };
            window.speechSynthesis.speak(utt);
          } catch {
            setTtsUnavailableMsgId(msg.message_id);
          }
        } else {
          setTtsUnavailableMsgId(msg.message_id);
        }
      }
    },
    [speakingMsgId, stopAllSpeech],
  );

  // Fetch protected image previews scoped by JWT
  useEffect(() => {
    if (!activeChat) return;
    const urls = new Set<string>();
    activeChat.active_attachments.forEach((a) => urls.add(a.url));
    activeChat.messages.forEach((m) => m.attachments.forEach((a) => urls.add(a.url)));

    urls.forEach((url) => {
      if (fetchedImgUrlsRef.current.has(url)) return;
      fetchedImgUrlsRef.current.add(url);
      sahayakApi
        .fetchProtectedImageObjectUrl(url)
        .then((objUrl) => setProtectedImgUrls((prev) => ({ ...prev, [url]: objUrl })))
        .catch(() => {
          // ignore
        });
    });
  }, [activeChat]);

  const persistActiveChatPointer = useCallback(
    (chatId: string | null) => {
      if (chatId) {
        sessionStorage.setItem(activeStorageKey, chatId);
      } else {
        sessionStorage.removeItem(activeStorageKey);
      }
    },
    [activeStorageKey],
  );

  const loadInitialChats = useCallback(
    async (lang: AssistantLanguage) => {
      setLoadingChat(true);
      try {
        const list = await sahayakApi.listConversations();
        setConversations(list);

        const savedActiveId = sessionStorage.getItem(activeStorageKey);
        const match = savedActiveId ? list.find((c) => c.chat_id === savedActiveId) : undefined;
        const target = match || list[0];

        if (target) {
          const detail = await sahayakApi.getConversation(target.chat_id);
          detail.messages.forEach((m) => {
            if (m.role === 'assistant') spokenIdsRef.current.add(m.message_id);
          });
          setActiveChat(detail);
          persistActiveChatPointer(detail.chat_id);
        } else {
          const created = await sahayakApi.createConversation({ language: lang });
          setActiveChat(created);
          persistActiveChatPointer(created.chat_id);
          setConversations(await sahayakApi.listConversations());
        }
      } catch (err) {
        toast.error(err instanceof Error ? err.message : 'Unable to load NYAYA SAHAYAK conversations');
      } finally {
        setLoadingChat(false);
      }
    },
    [activeStorageKey, persistActiveChatPointer, toast],
  );

  useEffect(() => {
    void loadInitialChats('en');
  }, [loadInitialChats]);

  useEffect(() => {
    chatBottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [activeChat?.messages.length, streamingText, optimisticUserText, sendError]);

  const handleToggleVoiceOutput = async () => {
    const next = !voiceEnabled;
    setVoiceEnabled(next);
    if (!next) {
      stopAllSpeech();
    }
    try {
      const updated = await api.updateProfile({ voice_output_enabled: next });
      onUserUpdated(updated);
      toast.info(
        next ? 'Voice Output ON — replies will be spoken automatically.' : 'Voice Output OFF — text-only mode.',
        { dedupKey: 'voice-toggle' },
      );
    } catch (err) {
      setVoiceEnabled(!next);
      toast.error(err instanceof Error ? err.message : 'Failed to update voice setting');
    }
  };

  const clearComposerUploads = useCallback((revokeUrls = true) => {
    setPendingUploads((prev) => {
      if (revokeUrls) {
        prev.forEach((p) => URL.revokeObjectURL(p.previewUrl));
      }
      return [];
    });
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  }, []);

  const handleNewChat = async () => {
    stopAllSpeech();
    clearComposerUploads(true);
    setMicHint(null);
    setSendError(null);

    // If current chat is already a blank unused draft with zero messages/images, just focus composer
    if (activeChat && activeChat.messages.length === 0 && activeChat.active_attachments.length === 0) {
      composerRef.current?.focus();
      return;
    }

    setLoadingChat(true);
    try {
      const created = await sahayakApi.createConversation({ language: selectedLang });
      setActiveChat(created);
      persistActiveChatPointer(created.chat_id);
      setConversations(await sahayakApi.listConversations(searchQuery));
      composerRef.current?.focus();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Could not start a new chat');
    } finally {
      setLoadingChat(false);
    }
  };

  const handleSelectChat = async (chatId: string) => {
    if (activeChat?.chat_id === chatId) return;
    stopAllSpeech();
    clearComposerUploads(true);
    setSendError(null);
    setLoadingChat(true);
    try {
      const detail = await sahayakApi.getConversation(chatId);
      detail.messages.forEach((m) => {
        if (m.role === 'assistant') spokenIdsRef.current.add(m.message_id);
      });
      setActiveChat(detail);
      persistActiveChatPointer(detail.chat_id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Could not open conversation');
    } finally {
      setLoadingChat(false);
    }
  };

  const handleRenameChat = async (chatId: string, newTitle: string) => {
    try {
      const updated = await sahayakApi.renameConversation(chatId, newTitle);
      setConversations(await sahayakApi.listConversations(searchQuery));
      if (activeChat?.chat_id === chatId) {
        setActiveChat((prev) => (prev ? { ...prev, title: updated.title } : updated));
      }
      toast.success('Conversation renamed.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Rename failed');
    }
  };

  const handleDeleteChat = async (chatId: string) => {
    try {
      await sahayakApi.deleteConversation(chatId);
      const list = await sahayakApi.listConversations(searchQuery);
      setConversations(list);
      if (activeChat?.chat_id === chatId) {
        if (list.length > 0) {
          const next = await sahayakApi.getConversation(list[0].chat_id);
          next.messages.forEach((m) => {
            if (m.role === 'assistant') spokenIdsRef.current.add(m.message_id);
          });
          setActiveChat(next);
          persistActiveChatPointer(next.chat_id);
        } else {
          const fresh = await sahayakApi.createConversation({ language: selectedLang });
          setActiveChat(fresh);
          persistActiveChatPointer(fresh.chat_id);
          setConversations(await sahayakApi.listConversations());
        }
      }
      toast.info('Conversation deleted.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to delete conversation');
    }
  };

  const handleAttachFiles = (filesList: FileList | null) => {
    if (!filesList || filesList.length === 0) return;
    const validExts = ['image/jpeg', 'image/png', 'image/webp'];
    const existingSides = new Set<string>([
      ...(activeChat?.active_attachments.map((a) => a.side) || []),
      ...pendingUploads.map((p) => p.side),
    ]);
    const existingSignatures = new Set<string>(
      pendingUploads.map((p) => `${p.file.name}:${p.file.size}:${p.file.lastModified}`),
    );
    const nextItems: PendingUpload[] = [];
    Array.from(filesList).forEach((file) => {
      if (!validExts.includes(file.type) && !/\.(jpe?g|png|webp)$/i.test(file.name)) {
        toast.warning(`Skipped '${file.name}': only JPG, PNG, and WEBP images are supported.`);
        return;
      }
      const sig = `${file.name}:${file.size}:${file.lastModified}`;
      if (existingSignatures.has(sig)) {
        return;
      }
      existingSignatures.add(sig);
      let nextSide: 'front' | 'back' | 'side' = 'front';
      if (!existingSides.has('front')) nextSide = 'front';
      else if (!existingSides.has('back')) nextSide = 'back';
      else nextSide = 'side';
      existingSides.add(nextSide);
      nextItems.push({
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        file,
        previewUrl: URL.createObjectURL(file),
        side: nextSide,
      });
    });
    if (nextItems.length > 0) {
      setPendingUploads((prev) => [...prev, ...nextItems]);
    }
  };

  const lastSendModeRef = useRef<'text' | 'voice'>('text');

  const sendMessage = async (
    overrideText?: string,
    explicitMode?: 'text' | 'voice',
    retryClientRequestId?: string,
  ) => {
    if (sendingRef.current || sending || isRecording) return;
    const textToSend = (overrideText !== undefined ? overrideText : inputText).trim();
    const imagesToSend = [...pendingUploads];

    if (!textToSend && imagesToSend.length === 0) {
      return;
    }

    const inputMode: 'text' | 'voice' =
      explicitMode || (voiceState === 'TRANSCRIPTION_READY' ? 'voice' : 'text');
    lastSendModeRef.current = inputMode;
    const clientRequestId =
      retryClientRequestId || `req-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;

    setSendError(null);
    sendingRef.current = true;
    let targetChat = activeChat;
    try {
      if (!targetChat) {
        targetChat = await sahayakApi.createConversation({ language: selectedLang });
        setActiveChat(targetChat);
        persistActiveChatPointer(targetChat.chat_id);
      }
    } catch (err) {
      sendingRef.current = false;
      const msg = err instanceof Error ? err.message : 'Unable to start conversation';
      setSendError({
        message: msg,
        retryText: textToSend,
        retryMode: inputMode,
        retryClientRequestId: clientRequestId,
      });
      toast.error(msg);
      return;
    }

    stopAllSpeech();
    setSending(true);
    setSendingWithImages(imagesToSend.length > 0);
    setMicHint(null);
    setVoiceState('IDLE');
    setVoiceDurationSec(0);
    setInterimTranscript('');
    setOptimisticUserText(
      textToSend || `Uploaded ${imagesToSend.map((i) => i.side.toUpperCase()).join(', ')} photo(s)`,
    );
    setStreamingText('');
    const prevDraft = overrideText === undefined ? inputText : null;
    if (overrideText === undefined) {
      setInputText('');
      if (composerRef.current) {
        composerRef.current.style.height = 'auto';
      }
    }
    // Clear composer staged attachments immediately so they are never sent twice on follow-ups
    if (imagesToSend.length > 0) {
      clearComposerUploads(false);
    }

    try {
      let finalDetail: SahayakConversationDetail;
      let assistantReply: SahayakMessage;

      if (imagesToSend.length > 0) {
        const res = await sahayakApi.sendMessageWithImages(targetChat.chat_id, {
          message: textToSend,
          client_request_id: clientRequestId,
          images: imagesToSend.map((p) => ({ file: p.file, side: p.side })),
        });
        finalDetail = res;
        assistantReply = res.latest_assistant_message;
        imagesToSend.forEach((p) => URL.revokeObjectURL(p.previewUrl));
      } else {
        const streamed = await sahayakApi.streamTextMessage(
          targetChat.chat_id,
          { message: textToSend, input_mode: inputMode, client_request_id: clientRequestId },
          (acc) => setStreamingText(acc),
        );
        finalDetail = streamed.conversation;
        assistantReply = streamed.assistantMessage;
      }

      finalDetail.messages.forEach((m) => {
        if (m.role === 'assistant' && m.message_id !== assistantReply.message_id) {
          spokenIdsRef.current.add(m.message_id);
        }
      });

      setActiveChat(finalDetail);
      persistActiveChatPointer(finalDetail.chat_id);
      setStreamingText('');
      setOptimisticUserText(null);
      setConversations(await sahayakApi.listConversations(searchQuery));

      if (assistantReply.language && assistantReply.language !== selectedLang) {
        setSelectedLang(assistantReply.language);
      }

      if (voiceEnabled) {
        void speakMessage(assistantReply, false);
      } else {
        spokenIdsRef.current.add(assistantReply.message_id);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to reach NYAYA SAHAYAK right now.';
      setSendError({
        message: msg,
        retryText: textToSend,
        retryMode: inputMode,
        retryClientRequestId: clientRequestId,
      });
      toast.error(msg);
      setOptimisticUserText(null);
      setStreamingText('');
      // Restore staged draft/attachments ONLY when transmission failed so user can retry cleanly
      if (imagesToSend.length > 0) {
        setPendingUploads((prev) => (prev.length > 0 ? prev : imagesToSend));
      }
      if (prevDraft !== null) {
        setInputText((cur) => cur || prevDraft);
      }
    } finally {
      sendingRef.current = false;
      setSending(false);
      setSendingWithImages(false);
    }
  };

  const finalizeStoppedVoice = useCallback(
    (langSnapshot: AssistantLanguage, aborted: boolean) => {
      if (voiceTimerRef.current) {
        window.clearInterval(voiceTimerRef.current);
        voiceTimerRef.current = null;
      }
      if (aborted) {
        setInputText(preRecordingTextRef.current);
        setVoiceState('IDLE');
        setInterimTranscript('');
        setMicHint(null);
        return;
      }
      const combinedSpoken = `${finalVoiceChunksRef.current} ${interimVoiceRef.current}`.replace(/\s+/g, ' ').trim();
      setInterimTranscript('');
      if (!combinedSpoken) {
        setVoiceState('IDLE');
        setMicHint((prev) => prev || LANGUAGE_META[langSnapshot].micUnclear);
        return;
      }
      const base = preRecordingTextRef.current.trim();
      const merged = base ? `${base} ${combinedSpoken}` : combinedSpoken;
      setInputText(merged);
      setVoiceState('TRANSCRIPTION_READY');
      setMicHint(LANGUAGE_META[langSnapshot].micReady);
      // Allow immediate review/editing before explicit Send; NEVER auto-submit
      window.setTimeout(() => {
        if (composerRef.current) {
          composerRef.current.focus();
          composerRef.current.style.height = 'auto';
          composerRef.current.style.height = `${Math.min(composerRef.current.scrollHeight, 128)}px`;
        }
      }, 20);
    },
    [],
  );

  const stopMicRecording = useCallback(() => {
    micCancelFlagRef.current = false;
    setVoiceState('STOPPED');
    const rec = recognitionRef.current;
    recognitionRef.current = null;
    if (rec) {
      try {
        rec.stop();
      } catch {
        finalizeStoppedVoice(selectedLang, false);
      }
    } else {
      finalizeStoppedVoice(selectedLang, false);
    }
  }, [finalizeStoppedVoice, selectedLang]);

  const cancelMicRecording = useCallback(() => {
    micCancelFlagRef.current = true;
    const rec = recognitionRef.current;
    recognitionRef.current = null;
    if (rec) {
      try {
        rec.abort();
      } catch {
        // ignore
      }
    }
    finalizeStoppedVoice(selectedLang, true);
  }, [finalizeStoppedVoice, selectedLang]);

  const startMicRecording = () => {
    if (voiceState === 'RECORDING') {
      stopMicRecording();
      return;
    }
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      setVoiceState('IDLE');
      setMicHint(LANGUAGE_META[selectedLang].micUnsupported);
      return;
    }

    stopAllSpeech();
    setMicHint(null);
    preRecordingTextRef.current = inputText;
    finalVoiceChunksRef.current = '';
    interimVoiceRef.current = '';
    micCancelFlagRef.current = false;

    const langSnapshot = selectedLang;
    const recognition = new SpeechRec();
    recognition.lang = LANGUAGE_META[langSnapshot].speechLocale;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;
    recognition.continuous = true;

    recognitionRef.current = recognition;
    setVoiceDurationSec(0);
    setInterimTranscript('');
    setVoiceState('RECORDING');

    if (voiceTimerRef.current) {
      window.clearInterval(voiceTimerRef.current);
    }
    voiceTimerRef.current = window.setInterval(() => {
      setVoiceDurationSec((s) => s + 1);
    }, 1000);

    recognition.onresult = (event: any) => {
      let finals = '';
      let interims = '';
      for (let i = 0; i < (event?.results?.length || 0); i += 1) {
        const res = event.results[i];
        const seg = (res?.[0]?.transcript || '').trim();
        if (!seg) continue;
        if (res.isFinal) {
          finals += `${seg} `;
        } else {
          interims += `${seg} `;
        }
      }
      finalVoiceChunksRef.current = finals.trim();
      interimVoiceRef.current = interims.trim();
      setInterimTranscript(`${finalVoiceChunksRef.current} ${interimVoiceRef.current}`.trim());
    };

    recognition.onerror = (event: any) => {
      if (voiceTimerRef.current) {
        window.clearInterval(voiceTimerRef.current);
        voiceTimerRef.current = null;
      }
      recognitionRef.current = null;
      if (micCancelFlagRef.current) {
        finalizeStoppedVoice(langSnapshot, true);
        return;
      }
      if (event?.error === 'not-allowed' || event?.error === 'service-not-allowed') {
        setVoiceState('IDLE');
        setMicHint(LANGUAGE_META[langSnapshot].micPermDenied);
      } else if (event?.error === 'aborted') {
        finalizeStoppedVoice(langSnapshot, false);
      } else {
        // Keep any already-spoken words rather than wiping them on no-speech / network hiccup
        const hasPartial = Boolean(`${finalVoiceChunksRef.current} ${interimVoiceRef.current}`.trim());
        if (hasPartial) {
          finalizeStoppedVoice(langSnapshot, false);
        } else {
          setVoiceState('IDLE');
          setMicHint(LANGUAGE_META[langSnapshot].micUnclear);
        }
      }
    };

    recognition.onend = () => {
      recognitionRef.current = null;
      if (micCancelFlagRef.current) {
        finalizeStoppedVoice(langSnapshot, true);
        return;
      }
      finalizeStoppedVoice(langSnapshot, false);
    };

    try {
      recognition.start();
    } catch {
      if (voiceTimerRef.current) {
        window.clearInterval(voiceTimerRef.current);
        voiceTimerRef.current = null;
      }
      setVoiceState('IDLE');
      recognitionRef.current = null;
      setMicHint(LANGUAGE_META[langSnapshot].micUnclear);
    }
  };

  const langMeta = LANGUAGE_META.en;
  const voiceLocaleMeta = LANGUAGE_META[selectedLang] || LANGUAGE_META.en;
  const isWelcomeState =
    !loadingChat &&
    activeChat !== null &&
    activeChat.messages.length === 0 &&
    !optimisticUserText;

  // ==========================================================
  // FULL-SCREEN FUTURISTIC NYAYA SAHAYAK + HISTORY SIDEBAR
  // ==========================================================
  return (
    <div className="h-[100dvh] w-full relative flex overflow-hidden text-[#F2F5F8] nv-sahayak-typography">
      <SahayakCosmicBackdrop />

      {/* Left Collapsible Conversation History Sidebar (displays NYAYA VISION logo once) */}
      <SahayakSidebar
        conversations={conversations}
        activeChatId={activeChat?.chat_id || null}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        onSelectChat={(id) => void handleSelectChat(id)}
        onNewChat={() => void handleNewChat()}
        onRenameChat={handleRenameChat}
        onDeleteChat={handleDeleteChat}
        collapsed={sidebarCollapsed}
        onCollapseDesktop={() => setSidebarCollapsed(true)}
        mobileOpen={mobileSidebarOpen}
        onCloseMobile={() => setMobileSidebarOpen(false)}
      />

      {/* Main Content Area (Resizes cleanly beside collapsible sidebar) */}
      <div className="relative z-10 flex-1 flex flex-col min-w-0 h-full overflow-x-hidden">
        {/* Main Chat Header (NYAYA SAHAYAK identity only — no duplicate NYAYA VISION logo) */}
        <header className="h-14 sm:h-16 px-2.5 sm:px-6 border-b border-[#8DBBE8]/22 bg-[#101D35]/62 backdrop-blur-xl flex items-center justify-between gap-1.5 sm:gap-2 shrink-0 overflow-hidden">
          <div className="flex items-center gap-2 sm:gap-3 flex-1 min-w-0 overflow-hidden">
            {/* Tablet & Mobile Drawer Trigger (<1024px) */}
            <button
              type="button"
              aria-label="Open conversation history"
              onClick={() => setMobileSidebarOpen(true)}
              className="lg:hidden p-1.5 sm:p-2 rounded-xl border border-[#8DBBE8]/35 bg-[#172B49]/70 hover:bg-[#172B49] text-[#8DBBE8] cursor-pointer transition shrink-0"
            >
              <Menu className="w-4 h-4" />
            </button>

            {/* Desktop Expand Sidebar Trigger when collapsed (1024px+) */}
            {sidebarCollapsed && (
              <button
                type="button"
                aria-label="Expand conversation sidebar"
                onClick={() => setSidebarCollapsed(false)}
                className="hidden lg:flex p-2 rounded-xl border border-[#8DBBE8]/35 bg-[#172B49]/70 hover:bg-[#172B49] text-[#8DBBE8] cursor-pointer transition shrink-0"
              >
                <PanelLeftOpen className="w-4 h-4" />
              </button>
            )}

            <div className="flex items-center gap-2 sm:gap-2.5 min-w-0 overflow-hidden">
              <div className="hidden sm:block shrink-0">
                <SahayakOrbEmblem size="sm" />
              </div>
              <div className="min-w-0 overflow-hidden">
                <div className="flex items-center gap-2">
                  <span className="text-xs sm:text-base font-extrabold tracking-tight text-[#F2F5F8] truncate whitespace-nowrap">
                    NYAYA <span className="text-[#8DBBE8]">SAHAYAK</span>
                  </span>
                  <span className="hidden lg:inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-950/75 border border-emerald-400/40 text-[10.5px] font-semibold text-emerald-200 whitespace-nowrap shrink-0">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 shadow-[0_0_8px_#34d399]" />
                    <span>{langMeta.statusBadge}</span>
                  </span>
                </div>
                <div className="text-[11px] text-[#B9C9D9]/80 truncate hidden md:block">
                  {langMeta.brandSubtitle}
                </div>
              </div>
            </div>
          </div>

          {/* Header Right: Report Suspicious Product, Voice Output switch, Profile, Sign Out */}
          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
            <button
              type="button"
              onClick={() => navigate('/consumer-reports')}
              aria-label="Report Suspicious Product"
              title="Report Suspicious Product"
              className="flex items-center gap-1 px-2 sm:px-2.5 py-1 sm:py-1.5 rounded-xl bg-[#172B49]/75 border border-[#8DBBE8]/35 hover:border-[#8DBBE8]/70 text-[11px] font-semibold text-[#F2F5F8] cursor-pointer transition"
            >
              <FileWarning className="w-3.5 h-3.5 text-amber-300 shrink-0" />
              <span className="hidden sm:inline">Report Issue</span>
            </button>

            {/* Global Voice Output Switch */}
            <button
              type="button"
              role="switch"
              aria-checked={voiceEnabled}
              aria-label="Toggle Voice Output"
              onClick={() => void handleToggleVoiceOutput()}
              className="flex items-center gap-1.5 sm:gap-2 px-2 sm:px-3 py-1 sm:py-1.5 rounded-xl bg-[#172B49]/75 border border-[#8DBBE8]/35 hover:border-[#8DBBE8]/65 text-xs font-semibold text-[#F2F5F8] cursor-pointer transition"
            >
              {voiceEnabled ? (
                <Volume2 className="w-3.5 h-3.5 text-[#8DBBE8]" />
              ) : (
                <VolumeX className="w-3.5 h-3.5 text-[#B9C9D9]/65" />
              )}
              <span className="hidden md:inline">Voice Output</span>
              <span
                className={`relative w-6 sm:w-8 h-3.5 sm:h-4 rounded-full transition-colors duration-200 shrink-0 ${
                  voiceEnabled ? 'bg-[#8DBBE8]' : 'bg-[#091224] border border-[#B9C9D9]/35'
                }`}
              >
                <span
                  className={`absolute top-0.5 left-0.5 w-2.5 sm:w-3 h-2.5 sm:h-3 rounded-full transition-transform duration-200 ${
                    voiceEnabled ? 'translate-x-2.5 sm:translate-x-4 bg-[#101D35]' : 'translate-x-0 bg-[#B9C9D9]'
                  }`}
                />
              </span>
            </button>

            {/* Profile Avatar -> Password Change Modal */}
            {onOpenChangePassword && (
              <button
                type="button"
                aria-label="Open change password"
                title={`${user.full_name} — Change Password`}
                onClick={onOpenChangePassword}
                className="w-7 h-7 sm:w-9 sm:h-9 rounded-full bg-[#172B49]/85 border border-[#8DBBE8]/55 hover:border-[#8DBBE8] flex items-center justify-center text-xs font-extrabold text-[#F2F5F8] cursor-pointer transition shrink-0"
              >
                <UserIcon className="w-3.5 h-3.5 sm:w-4 sm:h-4 text-[#8DBBE8]" />
              </button>
            )}

            {/* Sign Out */}
            {onLogout && (
              <button
                type="button"
                aria-label="Sign Out"
                title="Sign Out"
                onClick={onLogout}
                className="p-1.5 sm:p-2 rounded-xl border border-[#B9C9D9]/30 bg-[#172B49]/65 hover:bg-[#172B49] hover:border-[#8DBBE8]/60 text-[#B9C9D9] hover:text-[#F2F5F8] cursor-pointer transition shrink-0"
              >
                <LogOut className="w-3.5 h-3.5 sm:w-4 sm:h-4 text-[#8DBBE8]" />
              </button>
            )}
          </div>
        </header>

        {/* Scrollable Workspace: Centered Welcome Hero OR Conversation Stream */}
        <div className="flex-1 overflow-y-auto nv-sahayak-scroll px-3 sm:px-6 py-4 flex flex-col">
          {loadingChat ? (
            <div className="flex-1 flex flex-col items-center justify-center gap-3 text-xs text-[#B9C9D9]">
              <div className="flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-[#8DBBE8] nv-sahayak-dot" />
                <span className="w-2 h-2 rounded-full bg-[#8DBBE8] nv-sahayak-dot [animation-delay:0.2s]" />
                <span className="w-2 h-2 rounded-full bg-[#8DBBE8] nv-sahayak-dot [animation-delay:0.4s]" />
              </div>
              <span>Loading NYAYA SAHAYAK conversation...</span>
            </div>
          ) : isWelcomeState ? (
            /* =====================================================
               MAIN HERO WELCOME SCREEN MATCHING VISUAL REFERENCE
               ===================================================== */
            <div className="flex-1 max-w-5xl w-full mx-auto flex flex-col items-center justify-center py-2 sm:py-4 gap-5 nv-fade-in">
              {/* Central Orbital AI Legal Metrology Visual */}
              <SahayakOrbEmblem size="hero" />

              {/* Hero Heading & Taglines */}
              <div className="text-center space-y-3 max-w-2xl px-2">
                <div className="flex items-center justify-center gap-3 sm:gap-5">
                  <span className="hidden sm:block h-px w-14 bg-gradient-to-r from-transparent to-[#8DBBE8]/55" />
                  <h1 className="text-2xl sm:text-4xl font-extrabold tracking-tight text-[#F2F5F8]">
                    {langMeta.heroGreeting}
                    <span className="text-[#8DBBE8]">{langMeta.heroHighlight}</span>
                  </h1>
                  <span className="hidden sm:block h-px w-14 bg-gradient-to-l from-transparent to-[#8DBBE8]/55" />
                </div>

                <p className="text-xs sm:text-[15px] text-[#B9C9D9] leading-relaxed">
                  {langMeta.heroSubtitle}
                </p>

                <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-[#172B49]/72 border border-[#8DBBE8]/35 text-[11.5px] sm:text-xs font-medium text-[#F2F5F8]/90 shadow-[0_0_20px_rgba(141,187,232,0.12)]">
                  <MessageCircle className="w-3.5 h-3.5 text-[#8DBBE8] shrink-0" />
                  <span>{langMeta.heroPill}</span>
                </div>
              </div>

              {/* Four Premium Suggested Prompt Cards */}
              <div className="w-full grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5 pt-1">
                {langMeta.cards.map((card) => {
                  const Icon = card.icon;
                  return (
                    <button
                      key={card.title}
                      type="button"
                      onClick={() => void sendMessage(card.prompt, 'text')}
                      className="group nv-sahayak-glass-card rounded-2xl p-4 text-left flex flex-col justify-between gap-2.5 cursor-pointer"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex items-center gap-2.5 min-w-0">
                          <div className="w-8 h-8 rounded-xl bg-[#8DBBE8]/14 border border-[#8DBBE8]/30 flex items-center justify-center shrink-0">
                            <Icon className="w-4 h-4 text-[#8DBBE8]" />
                          </div>
                          <h2 className="text-xs sm:text-[13px] font-bold text-[#F2F5F8] leading-snug">
                            {card.title}
                          </h2>
                        </div>
                        <span className="w-6 h-6 rounded-full border border-[#8DBBE8]/30 flex items-center justify-center text-[#8DBBE8] group-hover:bg-[#8DBBE8]/20 transition shrink-0">
                          <ChevronRight className="w-3.5 h-3.5" />
                        </span>
                      </div>
                      <p className="text-[11.5px] text-[#B9C9D9]/85 leading-relaxed">
                        {card.description}
                      </p>
                    </button>
                  );
                })}
              </div>
            </div>
          ) : (
            /* =====================================================
               CONVERSATION MESSAGE TIMELINE (COMFORTABLE READ WIDTH)
               ===================================================== */
            <div className="max-w-4xl w-full mx-auto space-y-4 pb-3">
              {/* Active Package Photos Strip if any uploaded in this conversation */}
              {activeChat && activeChat.active_attachments.length > 0 && (
                <div className="flex items-center gap-2 overflow-x-auto pb-1">
                  <span className="text-[11px] font-bold text-[#8DBBE8] shrink-0">
                    Uploaded Views:
                  </span>
                  {activeChat.active_attachments.map((att: SahayakAttachment) => (
                    <div
                      key={att.image_id}
                      className="flex items-center gap-2 rounded-xl px-2.5 py-1.5 bg-[#172B49]/75 border border-[#8DBBE8]/30 shrink-0"
                    >
                      {protectedImgUrls[att.url] ? (
                        <img
                          src={protectedImgUrls[att.url]}
                          alt={att.filename}
                          className="w-7 h-7 rounded object-contain bg-[#091224] border border-[#8DBBE8]/25"
                        />
                      ) : (
                        <div className="w-7 h-7 rounded bg-[#091224]" />
                      )}
                      <div className="text-[10.5px] leading-tight">
                        <div className="font-bold uppercase text-[#F2F5F8]">{att.side}</div>
                        <div className="text-[#B9C9D9]/80">{att.quality_status}</div>
                      </div>
                      <button
                        type="button"
                        aria-label={`Remove ${att.side} image`}
                        onClick={() => {
                          sahayakApi
                            .removeImage(activeChat.chat_id, att.image_id)
                            .then((updated) => setActiveChat(updated))
                            .catch((e) => toast.error(e.message));
                        }}
                        className="p-0.5 rounded hover:bg-red-500/20 text-[#B9C9D9] hover:text-red-300 cursor-pointer"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    </div>
                  ))}
                </div>
              )}

              {activeChat?.messages.map((msg) => {
                const isUser = msg.role === 'user';
                const isThisSpeaking = speakingMsgId === msg.message_id;
                const isThisLoading = loadingTtsMsgId === msg.message_id;
                const blockedPlay = autoplayBlockedMsgId === msg.message_id;

                return (
                  <div
                    key={msg.message_id}
                    className={`flex nv-sahayak-msg-enter ${isUser ? 'justify-end' : 'justify-start'}`}
                  >
                    <div
                      className={`rounded-2xl px-4 sm:px-6 py-4 ${
                        isUser
                          ? 'max-w-[85%] sm:max-w-[74%] bg-[#8DBBE8]/18 backdrop-blur-md border border-[#8DBBE8]/45 text-[#F2F5F8] rounded-br-sm shadow-[0_6px_22px_rgba(8,18,38,0.35)]'
                          : 'w-full sm:max-w-[94%] bg-[#101D35]/78 backdrop-blur-md border border-[#B9C9D9]/25 text-[#F2F5F8] rounded-bl-sm shadow-[0_8px_28px_rgba(5,12,26,0.4)]'
                      }`}
                    >
                      {!isUser && (
                        <div className="flex items-center justify-between gap-2 pb-2 mb-2 border-b border-[#8DBBE8]/20 flex-wrap">
                          <div className="flex items-center gap-2">
                            <Sparkles className="w-3.5 h-3.5 text-[#8DBBE8]" />
                            <span className="text-[11px] font-extrabold tracking-wide text-[#F2F5F8]">
                              NYAYA SAHAYAK
                            </span>
                            <span className="px-1.5 py-0.5 rounded bg-[#8DBBE8]/18 border border-[#8DBBE8]/35 text-[#8DBBE8] text-[10px] font-bold uppercase">
                              {msg.language}
                            </span>

                            {/* Animated Speaking Waveform Indicator */}
                            {isThisSpeaking && !isPaused && (
                              <span
                                aria-label="Assistant speaking"
                                className="inline-flex items-end gap-0.5 h-3.5 px-1.5"
                              >
                                <span className="w-0.5 h-full bg-[#8DBBE8] rounded-full nv-sahayak-voice-bar" />
                                <span className="w-0.5 h-full bg-[#8DBBE8] rounded-full nv-sahayak-voice-bar [animation-delay:0.15s]" />
                                <span className="w-0.5 h-full bg-[#8DBBE8] rounded-full nv-sahayak-voice-bar [animation-delay:0.3s]" />
                                <span className="w-0.5 h-full bg-[#8DBBE8] rounded-full nv-sahayak-voice-bar [animation-delay:0.45s]" />
                              </span>
                            )}
                          </div>

                          <div className="flex items-center gap-1.5">
                            {blockedPlay && (
                              <button
                                type="button"
                                onClick={() => void speakMessage(msg, true)}
                                className="flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-amber-400/20 text-amber-200 border border-amber-300/45 text-[10px] font-bold cursor-pointer"
                              >
                                <Play className="w-3 h-3" />
                                <span>Tap to Play Audio</span>
                              </button>
                            )}
                            <button
                              type="button"
                              aria-label={
                                isThisSpeaking && !isPaused
                                  ? 'Pause response speech'
                                  : isThisSpeaking && isPaused
                                  ? 'Resume response speech'
                                  : 'Listen to response'
                              }
                              onClick={() => void speakMessage(msg, true)}
                              disabled={isThisLoading}
                              className={`flex items-center gap-1 px-2.5 py-1 rounded-lg border text-[11px] font-semibold cursor-pointer transition ${
                                isThisSpeaking
                                  ? 'bg-[#8DBBE8] text-[#101D35] border-[#8DBBE8]'
                                  : 'bg-[#172B49]/80 hover:bg-[#1e375e] text-[#F2F5F8] border-[#8DBBE8]/35'
                              }`}
                            >
                              {isThisLoading ? (
                                <span>Preparing...</span>
                              ) : isThisSpeaking && !isPaused ? (
                                <>
                                  <Pause className="w-3 h-3" />
                                  <span>Pause</span>
                                </>
                              ) : isThisSpeaking && isPaused ? (
                                <>
                                  <Play className="w-3 h-3" />
                                  <span>Resume</span>
                                </>
                              ) : (
                                <>
                                  <Volume2 className="w-3 h-3 text-[#8DBBE8]" />
                                  <span>Listen</span>
                                </>
                              )}
                            </button>
                            {isThisSpeaking && (
                              <button
                                type="button"
                                aria-label="Stop speech playback"
                                onClick={stopAllSpeech}
                                className="p-1 rounded-lg border border-[#8DBBE8]/35 bg-[#172B49]/80 hover:bg-[#1e375e] text-[#B9C9D9] cursor-pointer"
                              >
                                <RotateCcw className="w-3 h-3" />
                              </button>
                            )}
                          </div>
                        </div>
                      )}

                      {msg.attachments.length > 0 && (
                        <div className="flex flex-wrap gap-2.5 mb-2.5">
                          {msg.attachments.map((att) => (
                            <div
                              key={att.image_id}
                              className="rounded-xl overflow-hidden border border-[#8DBBE8]/40 bg-[#091224]/85"
                            >
                              {protectedImgUrls[att.url] ? (
                                <img
                                  src={protectedImgUrls[att.url]}
                                  alt={`${att.side} upload`}
                                  className="max-w-[160px] max-h-[120px] w-auto h-auto object-contain mx-auto"
                                />
                              ) : (
                                <div className="w-28 h-24 flex items-center justify-center text-[10px] text-[#B9C9D9]">
                                  Loading...
                                </div>
                              )}
                              <div className="px-2 py-0.5 text-[10px] font-bold uppercase bg-[#172B49] text-[#F2F5F8] text-center border-t border-[#8DBBE8]/25">
                                {att.side} • {att.quality_status}
                              </div>
                            </div>
                          ))}
                        </div>
                      )}

                      {isUser ? (
                        <div className="text-[14.5px] sm:text-[15px] whitespace-pre-wrap leading-relaxed">
                          {msg.content}
                        </div>
                      ) : (
                        <>
                          <FormattedAssistantText content={msg.content} />

                          {ttsUnavailableMsgId === msg.message_id && (
                            <div className="mt-2.5 flex items-center gap-2 px-3 py-1.5 rounded-xl bg-amber-500/12 border border-amber-400/35 text-[11px] text-amber-200">
                              <VolumeX className="w-3.5 h-3.5 shrink-0" />
                              <span>{LANGUAGE_META[msg.language].voiceUnavailable}</span>
                            </div>
                          )}

                          {msg.citations.length > 0 && (
                            <div className="mt-3 pt-2.5 border-t border-[#8DBBE8]/20 flex flex-wrap gap-1.5">
                              {msg.citations.map((cit, cIdx) => (
                                <span
                                  key={`${cit.rule_id || cit.source_title}-${cIdx}`}
                                  title={cit.snippet || cit.source_title}
                                  className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-[#172B49]/85 border border-[#8DBBE8]/30 text-[10px] text-[#B9C9D9]"
                                >
                                  <BookOpen className="w-2.5 h-2.5 text-[#8DBBE8]" />
                                  <span>{cit.rule_number || cit.notification_number || cit.source_title}</span>
                                  {cit.verification_status === 'PENDING_LEGAL_REVIEW' && (
                                    <span className="text-amber-300 font-semibold">(Pending Legal Review)</span>
                                  )}
                                </span>
                              ))}
                            </div>
                          )}
                        </>
                      )}
                    </div>
                  </div>
                );
              })}

              {optimisticUserText && (
                <div className="flex justify-end nv-sahayak-msg-enter">
                  <div className="max-w-[85%] rounded-2xl rounded-br-sm px-4 py-3 bg-[#8DBBE8]/18 border border-[#8DBBE8]/45 text-[#F2F5F8] text-sm">
                    {optimisticUserText}
                  </div>
                </div>
              )}

              {sending && (
                <div className="flex justify-start nv-sahayak-msg-enter">
                  <div className="max-w-[85%] rounded-2xl rounded-bl-sm px-4 py-3 bg-[#101D35]/78 backdrop-blur-md border border-[#B9C9D9]/25 text-[#F2F5F8]">
                    <div className="flex items-center gap-2 text-xs font-bold text-[#8DBBE8] pb-1.5 mb-1.5 border-b border-[#8DBBE8]/20">
                      <Sparkles className="w-3.5 h-3.5" />
                      <span>NYAYA SAHAYAK</span>
                      <span className="inline-flex items-center gap-1 ml-1">
                        <span className="w-1.5 h-1.5 rounded-full bg-[#8DBBE8] nv-sahayak-dot" />
                        <span className="w-1.5 h-1.5 rounded-full bg-[#8DBBE8] nv-sahayak-dot [animation-delay:0.2s]" />
                        <span className="w-1.5 h-1.5 rounded-full bg-[#8DBBE8] nv-sahayak-dot [animation-delay:0.4s]" />
                      </span>
                    </div>
                    {streamingText ? (
                      <FormattedAssistantText content={streamingText} />
                    ) : (
                      <span className="text-xs text-[#B9C9D9]">
                        {sendingWithImages
                          ? 'Inspecting package images with OpenCV & local OCR...'
                          : 'Searching Legal Metrology sources & crafting your answer...'}
                      </span>
                    )}
                  </div>
                </div>
              )}

              {sendError && !sending && (
                <div className="flex justify-start nv-sahayak-msg-enter">
                  <div className="rounded-2xl px-4 py-3 bg-red-950/60 border border-red-400/45 text-red-100 text-xs flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <AlertCircle className="w-4 h-4 text-red-300 shrink-0" />
                      <span>{sendError.message}</span>
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        void sendMessage(
                          sendError.retryText,
                          sendError.retryMode,
                          sendError.retryClientRequestId,
                        )
                      }
                      className="px-2.5 py-1 rounded-lg bg-red-500/30 hover:bg-red-500/45 border border-red-300/40 font-bold flex items-center gap-1 cursor-pointer shrink-0"
                    >
                      <RefreshCw className="w-3 h-3" />
                      <span>Retry</span>
                    </button>
                  </div>
                </div>
              )}

              <div ref={chatBottomRef} />
            </div>
          )}
        </div>

        {/* Bottom Docked Area: Voice Recording Bar + Pending Photos + Floating Glass Composer */}
        <div className="px-3 sm:px-6 pb-3 sm:pb-5 pt-2 shrink-0 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
          <div className="max-w-4xl mx-auto space-y-2.5">
            {/* Active Microphone / Transcription Ready / Voice Hint Banner */}
            {(isRecording || micHint) && (
              <div
                aria-live="polite"
                data-voice-state={voiceState}
                className={`rounded-2xl px-4 py-2.5 backdrop-blur-md border flex flex-wrap items-center justify-between gap-3 text-xs text-[#F2F5F8] ${
                  isRecording
                    ? 'bg-red-950/55 border-red-400/50'
                    : voiceState === 'TRANSCRIPTION_READY'
                    ? 'bg-emerald-950/50 border-emerald-400/45'
                    : 'bg-[#172B49]/90 border-[#8DBBE8]/45'
                }`}
              >
                <div className="flex items-center gap-2.5 flex-1 min-w-0">
                  {isRecording ? (
                    <>
                      <span className="inline-flex items-end gap-0.5 h-4 shrink-0">
                        <span className="w-1 h-full bg-red-400 rounded-full nv-sahayak-voice-bar" />
                        <span className="w-1 h-full bg-red-400 rounded-full nv-sahayak-voice-bar [animation-delay:0.15s]" />
                        <span className="w-1 h-full bg-red-400 rounded-full nv-sahayak-voice-bar [animation-delay:0.3s]" />
                      </span>
                      <span className="px-2 py-0.5 rounded-full bg-red-500/30 border border-red-300/45 font-mono text-[11px] font-bold text-red-100 shrink-0">
                        {formatVoiceDuration(voiceDurationSec)}
                      </span>
                      <span className="truncate font-medium">
                        {interimTranscript || langMeta.micPrompt}
                      </span>
                    </>
                  ) : voiceState === 'TRANSCRIPTION_READY' ? (
                    <>
                      <CheckCircle2 className="w-4 h-4 text-emerald-300 shrink-0" />
                      <span>{micHint || langMeta.micReady}</span>
                    </>
                  ) : (
                    <>
                      <AlertCircle className="w-4 h-4 text-[#8DBBE8] shrink-0" />
                      <span>{micHint}</span>
                    </>
                  )}
                </div>

                {isRecording ? (
                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      type="button"
                      onClick={stopMicRecording}
                      className="px-3 py-1 rounded-xl bg-red-600 hover:bg-red-700 text-white font-bold flex items-center gap-1.5 cursor-pointer"
                    >
                      <Square className="w-3 h-3 fill-current" />
                      <span>Stop</span>
                    </button>
                    <button
                      type="button"
                      aria-label="Cancel voice recording"
                      onClick={cancelMicRecording}
                      className="px-2.5 py-1 rounded-xl bg-[#101D35]/85 hover:bg-[#172B49] border border-[#B9C9D9]/35 text-[#F2F5F8] font-semibold flex items-center gap-1 cursor-pointer"
                    >
                      <Trash2 className="w-3 h-3" />
                      <span>Cancel</span>
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    aria-label="Dismiss microphone notice"
                    onClick={() => {
                      setMicHint(null);
                      if (voiceState === 'TRANSCRIPTION_READY') setVoiceState('IDLE');
                    }}
                    className="p-1 rounded-lg hover:bg-[#101D35] cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5 text-[#8DBBE8]" />
                  </button>
                )}
              </div>
            )}

            {/* Pending Product Image Attachment Previews */}
            {pendingUploads.length > 0 && (
              <div className="flex items-center gap-2.5 overflow-x-auto pb-1">
                {pendingUploads.map((item) => (
                  <div
                    key={item.id}
                    className="flex items-center gap-2.5 rounded-2xl p-2 bg-[#172B49]/85 backdrop-blur-md border border-[#8DBBE8]/40 shrink-0"
                  >
                    <img
                      src={item.previewUrl}
                      alt={item.file.name}
                      className="max-w-[56px] max-h-[56px] w-12 h-12 rounded-xl object-contain bg-[#091224] border border-[#8DBBE8]/25"
                    />
                    <div className="space-y-1">
                      <div className="text-[11px] font-semibold text-[#F2F5F8] max-w-[120px] truncate">
                        {item.file.name}
                      </div>
                      <select
                        aria-label={`Select package side for ${item.file.name}`}
                        value={item.side}
                        onChange={(e) => {
                          const nextSide = e.target.value as 'front' | 'back' | 'side';
                          setPendingUploads((prev) =>
                            prev.map((p) => (p.id === item.id ? { ...p, side: nextSide } : p)),
                          );
                        }}
                        className="text-[10px] font-bold uppercase bg-[#091224] text-[#8DBBE8] rounded-md px-2 py-0.5 border border-[#8DBBE8]/45 cursor-pointer"
                      >
                        <option value="front">Front</option>
                        <option value="back">Back</option>
                        <option value="side">Side</option>
                      </select>
                    </div>
                    <button
                      type="button"
                      aria-label={`Remove pending ${item.file.name}`}
                      onClick={() => {
                        URL.revokeObjectURL(item.previewUrl);
                        setPendingUploads((prev) => prev.filter((p) => p.id !== item.id));
                      }}
                      className="p-1 rounded-lg hover:bg-red-500/20 text-[#B9C9D9] hover:text-red-300 cursor-pointer"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}

            {/* Floating Glass Composer Container matching Visual Reference */}
            <div className="nv-sahayak-composer rounded-full sm:rounded-[26px] px-3 sm:px-4 py-2 flex items-end gap-2">
              <input
                ref={fileInputRef}
                type="file"
                accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
                multiple
                className="hidden"
                onChange={(e) => {
                  handleAttachFiles(e.target.files);
                  e.target.value = '';
                }}
              />

              <span className="hidden sm:flex w-8 h-8 rounded-full items-center justify-center text-[#8DBBE8] shrink-0 self-center">
                <Sparkles className="w-4 h-4" />
              </span>

              <textarea
                ref={composerRef}
                rows={1}
                value={inputText}
                disabled={sending}
                onChange={(e) => {
                  setInputText(e.target.value);
                  e.target.style.height = 'auto';
                  e.target.style.height = `${Math.min(e.target.scrollHeight, 128)}px`;
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    void sendMessage();
                  }
                }}
                placeholder={langMeta.placeholder}
                className="flex-1 bg-transparent resize-none text-xs sm:text-sm text-[#F2F5F8] placeholder:text-[#B9C9D9]/65 focus:outline-none py-2 max-h-32 leading-relaxed"
              />

              <div className="flex items-center gap-1 sm:gap-1.5 shrink-0 self-center">
                <button
                  type="button"
                  aria-label="Upload product image"
                  title="Upload Front, Back, or Side product photos"
                  disabled={sending || isRecording}
                  onClick={() => fileInputRef.current?.click()}
                  className="p-2 rounded-full text-[#B9C9D9] hover:text-[#F2F5F8] hover:bg-[#8DBBE8]/15 cursor-pointer transition disabled:opacity-45"
                >
                  <ImagePlus className="w-4 h-4 sm:w-5 sm:h-5" />
                </button>

                {isRecording ? (
                  <>
                    <button
                      type="button"
                      aria-label="Stop Recording"
                      title="Stop recording and review text before sending"
                      onClick={stopMicRecording}
                      className="px-2.5 py-1.5 rounded-full bg-red-600 hover:bg-red-700 text-white text-xs font-bold shadow-[0_0_16px_rgba(239,68,68,0.65)] flex items-center gap-1 cursor-pointer transition"
                    >
                      <Square className="w-3 h-3 fill-current" />
                      <span className="hidden sm:inline">Stop</span>
                    </button>
                    <button
                      type="button"
                      aria-label="Discard recording"
                      title="Cancel and discard voice recording"
                      onClick={cancelMicRecording}
                      className="p-2 rounded-full bg-[#172B49] hover:bg-[#1e375e] border border-[#B9C9D9]/35 text-[#B9C9D9] hover:text-white cursor-pointer transition"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  </>
                ) : (
                  <button
                    type="button"
                    aria-label="Start voice input"
                    title={`Speak naturally (last language: ${voiceLocaleMeta.name}; review text before sending)`}
                    disabled={sending}
                    onClick={startMicRecording}
                    className="p-2 rounded-full text-[#B9C9D9] hover:text-[#F2F5F8] hover:bg-[#8DBBE8]/15 cursor-pointer transition disabled:opacity-45"
                  >
                    <Mic className="w-4 h-4 sm:w-5 sm:h-5" />
                  </button>
                )}

                <span className="w-px h-5 bg-[#8DBBE8]/25 mx-0.5 hidden sm:block" />

                <button
                  type="button"
                  aria-label="Send message"
                  disabled={sending || isRecording || (!inputText.trim() && pendingUploads.length === 0)}
                  onClick={() => void sendMessage()}
                  className="w-9 h-9 sm:w-10 sm:h-10 rounded-full bg-gradient-to-br from-[#8DBBE8] to-[#5ea0df] hover:brightness-110 text-[#101D35] shadow-[0_0_20px_rgba(141,187,232,0.5)] flex items-center justify-center cursor-pointer transition disabled:opacity-40 disabled:shadow-none disabled:cursor-not-allowed"
                >
                  <Send className="w-4 h-4" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
