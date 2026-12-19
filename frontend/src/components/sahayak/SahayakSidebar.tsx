import React, { useEffect, useMemo, useState } from 'react';
import {
  Check,
  Image as ImageIcon,
  MessageSquare,
  MessageSquarePlus,
  MoreHorizontal,
  PanelLeftClose,
  Pencil,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import type { SahayakConversationSummary } from '../../types/sahayak';
import { getIstDayBucket, type IstDayBucket } from '../../utils/dateTime';

interface Props {
  conversations: SahayakConversationSummary[];
  activeChatId: string | null;
  searchQuery: string;
  onSearchChange: (q: string) => void;
  onSelectChat: (chatId: string) => void;
  onNewChat: () => void;
  onRenameChat: (chatId: string, newTitle: string) => Promise<void>;
  onDeleteChat: (chatId: string) => Promise<void>;
  collapsed: boolean;
  onCollapseDesktop: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

type DateGroupKey = IstDayBucket;

function groupConversationsByDate(
  items: SahayakConversationSummary[],
): { group: DateGroupKey; items: SahayakConversationSummary[] }[] {
  const now = new Date();
  const buckets: Record<DateGroupKey, SahayakConversationSummary[]> = {
    Today: [],
    Yesterday: [],
    'Previous 7 Days': [],
    Older: [],
  };

  for (const item of items) {
    const bucket = getIstDayBucket(item.updated_at || item.created_at, now);
    buckets[bucket].push(item);
  }

  return (['Today', 'Yesterday', 'Previous 7 Days', 'Older'] as DateGroupKey[])
    .filter((g) => buckets[g].length > 0)
    .map((g) => ({ group: g, items: buckets[g] }));
}

export const SahayakSidebar: React.FC<Props> = ({
  conversations,
  activeChatId,
  searchQuery,
  onSearchChange,
  onSelectChat,
  onNewChat,
  onRenameChat,
  onDeleteChat,
  collapsed,
  onCollapseDesktop,
  mobileOpen,
  onCloseMobile,
}) => {
  const [menuChatId, setMenuChatId] = useState<string | null>(null);
  const [editingChatId, setEditingChatId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState('');
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  // Lock background scroll while mobile drawer is open
  useEffect(() => {
    if (!mobileOpen) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = prev;
    };
  }, [mobileOpen]);

  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return conversations;
    return conversations.filter(
      (c) =>
        c.title.toLowerCase().includes(q) ||
        (c.last_message_preview || '').toLowerCase().includes(q),
    );
  }, [conversations, searchQuery]);

  const grouped = useMemo(() => groupConversationsByDate(filtered), [filtered]);

  const handleSaveRename = async (chatId: string) => {
    const trimmed = editTitle.trim();
    if (!trimmed) {
      setEditingChatId(null);
      return;
    }
    setBusyId(chatId);
    try {
      await onRenameChat(chatId, trimmed);
      setEditingChatId(null);
      setMenuChatId(null);
    } finally {
      setBusyId(null);
    }
  };

  const handleConfirmDelete = async (chatId: string) => {
    setBusyId(chatId);
    try {
      await onDeleteChat(chatId);
      setConfirmDeleteId(null);
      setMenuChatId(null);
    } finally {
      setBusyId(null);
    }
  };

  const renderSidebarBody = (isMobileDrawer: boolean) => (
    <div className="h-full flex flex-col bg-[#101D35]/92 backdrop-blur-xl text-[#F2F5F8] border-r border-[#8DBBE8]/22 pb-[env(safe-area-inset-bottom)]">
      {/* Sidebar Top Branding (Single official NYAYA VISION logo) + Collapse / Close */}
      <div className="px-3.5 py-2.5 border-b border-[#8DBBE8]/18 flex items-center justify-between gap-2 shrink-0">
        <div className="flex items-center gap-2 min-w-0">
          <img
            src="/assets/nyaya-vision-logo-header.png"
            alt="NYAYA VISION"
            className="h-9 w-auto max-w-[175px] object-contain object-left select-none"
          />
        </div>

        <button
          type="button"
          aria-label={isMobileDrawer ? 'Close history sidebar' : 'Collapse sidebar'}
          onClick={isMobileDrawer ? onCloseMobile : onCollapseDesktop}
          className="p-1.5 rounded-lg border border-transparent hover:border-[#8DBBE8]/35 hover:bg-[#172B49] text-[#B9C9D9] hover:text-[#F2F5F8] cursor-pointer transition shrink-0"
        >
          {isMobileDrawer ? <X className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
        </button>
      </div>

      {/* Prominent + New Chat & Search */}
      <div className="p-3 space-y-2.5 border-b border-[#8DBBE8]/15 shrink-0">
        <button
          type="button"
          onClick={() => {
            onNewChat();
            if (isMobileDrawer) onCloseMobile();
          }}
          className="w-full flex items-center justify-center gap-2 px-3 py-2.5 rounded-xl bg-[#172B49]/90 hover:bg-[#1c365c] border border-[#8DBBE8]/55 shadow-[0_0_18px_rgba(141,187,232,0.16)] hover:shadow-[0_0_22px_rgba(141,187,232,0.28)] text-xs font-bold text-[#F2F5F8] cursor-pointer transition"
        >
          <MessageSquarePlus className="w-4 h-4 text-[#8DBBE8]" />
          <span>+ New Chat</span>
        </button>

        <div className="relative">
          <Search className="w-3.5 h-3.5 text-[#8DBBE8]/75 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            aria-label="Search conversations"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search conversations..."
            className="w-full pl-8 pr-7 py-1.5 rounded-lg bg-[#091224]/75 border border-[#B9C9D9]/25 focus:border-[#8DBBE8]/75 text-xs text-[#F2F5F8] placeholder:text-[#B9C9D9]/45 focus:outline-none transition"
          />
          {searchQuery && (
            <button
              type="button"
              aria-label="Clear conversation search"
              onClick={() => onSearchChange('')}
              className="absolute right-2 top-1/2 -translate-y-1/2 text-[#B9C9D9]/65 hover:text-[#F2F5F8] cursor-pointer"
            >
              <X className="w-3 h-3" />
            </button>
          )}
        </div>
      </div>

      {/* Grouped Previous Conversations List */}
      <div className="flex-1 overflow-y-auto nv-sahayak-scroll px-2.5 py-2.5 space-y-4">
        <div className="px-1.5 text-[10px] font-bold uppercase tracking-wider text-[#B9C9D9]/65">
          Previous Conversations
        </div>

        {grouped.length === 0 ? (
          <div className="px-3 py-6 text-center text-xs text-[#B9C9D9]/60">
            {searchQuery.trim()
              ? 'No matching conversations found.'
              : 'Your saved chats will appear here.'}
          </div>
        ) : (
          grouped.map((section) => (
            <div key={section.group} className="space-y-1">
              <div className="px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-[#8DBBE8]/75">
                {section.group}
              </div>

              {section.items.map((c) => {
                const isActive = c.chat_id === activeChatId;
                const isEditing = editingChatId === c.chat_id;
                const isMenuOpen = menuChatId === c.chat_id;
                const isConfirmDel = confirmDeleteId === c.chat_id;

                return (
                  <div key={c.chat_id} className="relative">
                    {isEditing ? (
                      <div className="flex items-center gap-1 p-1.5 rounded-lg bg-[#172B49] border border-[#8DBBE8]/65">
                        <input
                          type="text"
                          autoFocus
                          aria-label="Rename conversation title"
                          value={editTitle}
                          onChange={(e) => setEditTitle(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') void handleSaveRename(c.chat_id);
                            if (e.key === 'Escape') setEditingChatId(null);
                          }}
                          className="flex-1 min-w-0 bg-[#091224] text-[#F2F5F8] text-xs px-2 py-1 rounded border border-[#8DBBE8]/40 focus:outline-none"
                        />
                        <button
                          type="button"
                          aria-label="Save conversation name"
                          disabled={busyId === c.chat_id}
                          onClick={() => void handleSaveRename(c.chat_id)}
                          className="p-1 rounded bg-[#8DBBE8]/25 text-[#8DBBE8] hover:bg-[#8DBBE8]/40 cursor-pointer"
                        >
                          <Check className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          aria-label="Cancel rename"
                          onClick={() => setEditingChatId(null)}
                          className="p-1 rounded text-[#B9C9D9]/75 hover:bg-[#101D35] cursor-pointer"
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    ) : (
                      <div
                        className={`group flex items-center gap-1.5 rounded-xl px-2.5 py-2 border transition cursor-pointer ${
                          isActive
                            ? 'bg-[#8DBBE8]/18 border-[#8DBBE8]/60 text-[#F2F5F8] shadow-[0_0_16px_rgba(141,187,232,0.14)]'
                            : 'bg-transparent border-transparent hover:bg-[#172B49]/75 hover:border-[#B9C9D9]/20 text-[#B9C9D9]'
                        }`}
                        onClick={() => {
                          setMenuChatId(null);
                          setConfirmDeleteId(null);
                          onSelectChat(c.chat_id);
                          if (isMobileDrawer) onCloseMobile();
                        }}
                      >
                        <MessageSquare
                          className={`w-3.5 h-3.5 shrink-0 ${
                            isActive ? 'text-[#8DBBE8]' : 'text-[#B9C9D9]/55'
                          }`}
                        />
                        <div className="flex-1 min-w-0">
                          <div className="text-xs font-semibold truncate text-[#F2F5F8]">
                            {c.title}
                          </div>
                          <div className="flex items-center gap-1.5 mt-0.5 text-[10px] text-[#B9C9D9]/65">
                            <span className="uppercase font-bold text-[#8DBBE8]/90">{c.language}</span>
                            <span>• {c.message_count} msgs</span>
                            {c.has_images && (
                              <span className="inline-flex items-center gap-0.5 text-[#8DBBE8]">
                                <ImageIcon className="w-2.5 h-2.5" />
                              </span>
                            )}
                          </div>
                        </div>

                        <button
                          type="button"
                          aria-label={`Conversation options for ${c.title}`}
                          onClick={(e) => {
                            e.stopPropagation();
                            setConfirmDeleteId(null);
                            setMenuChatId(isMenuOpen ? null : c.chat_id);
                          }}
                          className={`p-1 rounded-md hover:bg-[#101D35]/80 text-[#B9C9D9] hover:text-[#F2F5F8] cursor-pointer transition shrink-0 ${
                            isActive || isMenuOpen ? 'opacity-100' : 'opacity-80 md:opacity-0 md:group-hover:opacity-100'
                          }`}
                        >
                          <MoreHorizontal className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    )}

                    {/* Inline Three-Dot Dropdown (Rename & Delete with confirmation) */}
                    {isMenuOpen && !isEditing && (
                      <div
                        onClick={(e) => e.stopPropagation()}
                        className="mt-1 ml-4 mr-1 rounded-xl bg-[#0D182E] border border-[#8DBBE8]/35 shadow-xl p-1.5 z-30 space-y-1 text-xs"
                      >
                        {!isConfirmDel ? (
                          <>
                            <button
                              type="button"
                              onClick={() => {
                                setEditTitle(c.title);
                                setEditingChatId(c.chat_id);
                                setMenuChatId(null);
                              }}
                              className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg hover:bg-[#172B49] text-[#F2F5F8] cursor-pointer text-left"
                            >
                              <Pencil className="w-3.5 h-3.5 text-[#8DBBE8]" />
                              <span>Rename</span>
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteId(c.chat_id)}
                              className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg hover:bg-red-950/60 text-red-300 cursor-pointer text-left"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                              <span>Delete</span>
                            </button>
                          </>
                        ) : (
                          <div className="px-2 py-1.5 space-y-2">
                            <div className="text-[11px] font-semibold text-red-200">
                              Delete this conversation permanently?
                            </div>
                            <div className="flex items-center gap-1.5">
                              <button
                                type="button"
                                disabled={busyId === c.chat_id}
                                onClick={() => void handleConfirmDelete(c.chat_id)}
                                className="flex-1 px-2 py-1 rounded bg-red-600 hover:bg-red-700 text-white text-[11px] font-bold cursor-pointer"
                              >
                                Delete
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  setConfirmDeleteId(null);
                                  setMenuChatId(null);
                                }}
                                className="flex-1 px-2 py-1 rounded bg-[#172B49] hover:bg-[#223d66] text-[#F2F5F8] text-[11px] font-semibold cursor-pointer"
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          ))
        )}
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop / Laptop Collapsible Sidebar (1024px+) */}
      <aside
        aria-label="Conversation History Sidebar"
        className={`hidden lg:block shrink-0 transition-all duration-300 ease-out overflow-hidden relative z-20 ${
          collapsed ? 'w-0 opacity-0 border-r-0' : 'w-[272px] opacity-100'
        }`}
      >
        <div className="w-[272px] h-full">{renderSidebarBody(false)}</div>
      </aside>

      {/* Tablet & Mobile Slide-Over Drawer (<1024px) */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-[#050A14]/75 backdrop-blur-xs"
            onClick={onCloseMobile}
          />
          <aside
            aria-label="Mobile Conversation History"
            className="relative w-[280px] max-w-[85vw] h-full z-10 shadow-2xl"
          >
            {renderSidebarBody(true)}
          </aside>
        </div>
      )}
    </>
  );
};
