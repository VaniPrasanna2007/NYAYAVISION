import { getStoredToken } from './client';
import type {
  AssistantLanguage,
  SahayakConversationDetail,
  SahayakConversationSummary,
  SahayakMessage,
  SahayakTurnResponse,
} from '../types/sahayak';

async function sahayakFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers || {});
  if (!headers.has('Content-Type') && !(init.body instanceof FormData) && init.body) {
    headers.set('Content-Type', 'application/json');
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  const res = await fetch(`/api/v1/sahayak${path}`, { ...init, headers });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      msg = err.detail || err.message || msg;
    } catch {
      // ignore non-json
    }
    throw new Error(msg);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export const sahayakApi = {
  listConversations: (search?: string) => {
    const qs = search && search.trim() ? `?search=${encodeURIComponent(search.trim())}` : '';
    return sahayakFetch<SahayakConversationSummary[]>(`/conversations${qs}`);
  },

  createConversation: (payload?: { title?: string; language?: AssistantLanguage }) =>
    sahayakFetch<SahayakConversationDetail>('/conversations', {
      method: 'POST',
      body: JSON.stringify(payload || {}),
    }),

  getConversation: (chatId: string) =>
    sahayakFetch<SahayakConversationDetail>(`/conversations/${encodeURIComponent(chatId)}`),

  renameConversation: (chatId: string, title: string) =>
    sahayakFetch<SahayakConversationDetail>(`/conversations/${encodeURIComponent(chatId)}`, {
      method: 'PATCH',
      body: JSON.stringify({ title }),
    }),

  deleteConversation: (chatId: string) =>
    sahayakFetch<void>(`/conversations/${encodeURIComponent(chatId)}`, { method: 'DELETE' }),

  removeImage: (chatId: string, imageId: string) =>
    sahayakFetch<SahayakConversationDetail>(
      `/conversations/${encodeURIComponent(chatId)}/images/${encodeURIComponent(imageId)}`,
      { method: 'DELETE' },
    ),

  sendMessageWithImages: (
    chatId: string,
    payload: {
      message: string;
      language?: AssistantLanguage;
      images: { file: File; side: 'front' | 'back' | 'side' }[];
    },
  ) => {
    const fd = new FormData();
    fd.append('message', payload.message);
    if (payload.language) fd.append('language', payload.language);
    fd.append('sides_json', JSON.stringify(payload.images.map((i) => i.side)));
    payload.images.forEach((item) => fd.append('files', item.file));
    return sahayakFetch<SahayakTurnResponse>(`/conversations/${encodeURIComponent(chatId)}/messages`, {
      method: 'POST',
      body: fd,
    });
  },

  streamTextMessage: async (
    chatId: string,
    payload: { message: string; language?: AssistantLanguage; input_mode?: 'text' | 'voice' },
    onDelta: (accumulatedText: string) => void,
  ): Promise<{
    userMessage: SahayakMessage;
    assistantMessage: SahayakMessage;
    conversation: SahayakConversationDetail;
  }> => {
    const token = getStoredToken();
    const res = await fetch(`/api/v1/sahayak/conversations/${encodeURIComponent(chatId)}/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(payload),
    });
    if (!res.ok || !res.body) {
      let msg = `Stream failed (${res.status})`;
      try {
        const err = await res.json();
        msg = err.detail || msg;
      } catch {
        // ignore
      }
      throw new Error(msg);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';
    let accumulated = '';
    let finalResult: {
      userMessage: SahayakMessage;
      assistantMessage: SahayakMessage;
      conversation: SahayakConversationDetail;
    } | null = null;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n\n');
      buffer = lines.pop() || '';
      for (const block of lines) {
        const dataLine = block
          .split('\n')
          .find((l) => l.startsWith('data: '));
        if (!dataLine) continue;
        const parsed = JSON.parse(dataLine.slice(6));
        if (parsed.type === 'delta' && typeof parsed.text === 'string') {
          accumulated += parsed.text;
          onDelta(accumulated);
        } else if (parsed.type === 'done') {
          finalResult = {
            userMessage: parsed.user_message as SahayakMessage,
            assistantMessage: parsed.assistant_message as SahayakMessage,
            conversation: parsed.conversation as SahayakConversationDetail,
          };
        }
      }
    }
    if (!finalResult) {
      throw new Error('Assistant stream ended unexpectedly.');
    }
    return finalResult;
  },

  fetchTtsBlobUrl: async (text: string, language: AssistantLanguage): Promise<string> => {
    const token = getStoredToken();
    const res = await fetch('/api/v1/sahayak/tts', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ text, language }),
    });
    if (!res.ok) {
      throw new Error(`TTS failed (${res.status})`);
    }
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },

  fetchProtectedImageObjectUrl: async (imageUrl: string): Promise<string> => {
    const token = getStoredToken();
    const res = await fetch(imageUrl, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      throw new Error(`Image fetch failed (${res.status})`);
    }
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },
};
