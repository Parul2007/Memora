import React from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, Network, Clock, TrendingUp, Link as LinkIcon, AlertCircle } from 'lucide-react';
import { apiFetch } from '../../services/apiClient';
import useSWR from 'swr';

interface EntityProfile {
  entity: { name: string; label: string };
  stats: { mentions: number; relationships: number; updated_at: string };
  related_entities: Array<{ text: string; label: string; strength: number }>;
  memory_references: Array<{ id: string; type: string; importance: number; created_at: string }>;
  timeline: Array<{ id: string; type: string; importance: number; created_at: string }>;
}

export default function EntityDetailView({ 
  entityName, 
  isOpen, 
  onClose,
  onOpenMemory,
  onOpenEntity
}: { 
  entityName: string | null; 
  isOpen: boolean; 
  onClose: () => void;
  onOpenMemory: (id: string) => void;
  onOpenEntity: (id: string) => void;
}) {
  // The API reports "not found" and graph errors as { error } with status 200
  const fetcher = async (url: string) => {
    const data = await apiFetch<any>(url);
    if (data?.error) throw new Error(data.error);
    return data;
  };
  const profileKey = isOpen && entityName ? `/api/graph/entity/${encodeURIComponent(entityName)}` : null;
  const { data: profile, isLoading: loading } = useSWR<EntityProfile>(profileKey, fetcher);

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          initial={{ x: '100%' }}
          animate={{ x: 0 }}
          exit={{ x: '100%' }}
          transition={{ type: 'spring', damping: 30, stiffness: 300 }}
          className="absolute right-0 top-0 bottom-0 w-full sm:w-[480px] z-30 bg-[#FAFAF9] border-l border-[#e7e5e4] shadow-2xl flex flex-col"
        >
          {/* Header */}
          <div className="flex-shrink-0 bg-white border-b border-[#e7e5e4] px-6 py-5 flex justify-between items-start gap-4">
            <div className="flex items-center gap-3 min-w-0">
              <button 
                onClick={onClose}
                className="w-8 h-8 rounded-full bg-[#F0EFEA] text-[#565449] flex items-center justify-center hover:bg-[#e7e5e4] transition-colors flex-shrink-0"
              >
                <X size={16} />
              </button>
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2 mb-0.5">
                  <h1 className="text-xl font-serif font-bold text-[#11120D] truncate max-w-[200px]" title={entityName || ''}>{entityName}</h1>
                  {profile && (
                    <span className="text-[9px] font-bold px-1.5 py-0.5 bg-[#11120D] text-white rounded tracking-wider uppercase">
                      {profile.entity.label}
                    </span>
                  )}
                </div>
                <p className="text-[#78716c] text-[11px]">Entity Intelligence Profile</p>
              </div>
            </div>
            
            {profile && (
              <div className="flex gap-3 text-right flex-shrink-0">
                <div>
                  <div className="text-[9px] font-semibold text-[#A0988A] uppercase tracking-wider">Mentions</div>
                  <div className="text-sm font-bold text-[#11120D]">{profile.stats.mentions}</div>
                </div>
                <div className="w-px h-6 bg-[#e7e5e4] self-center"></div>
                <div>
                  <div className="text-[9px] font-semibold text-[#A0988A] uppercase tracking-wider">Links</div>
                  <div className="text-sm font-bold text-[#11120D]">{profile.stats.relationships}</div>
                </div>
              </div>
            )}
          </div>

          <div className="flex-1 overflow-y-auto p-6 space-y-6">
            {loading ? (
              <div className="animate-pulse space-y-6">
                <div className="h-24 bg-[#F0EFEA] rounded-xl"></div>
                <div className="h-32 bg-[#F0EFEA] rounded-xl"></div>
                <div className="h-40 bg-[#F0EFEA] rounded-xl"></div>
              </div>
            ) : profile ? (
              <div className="space-y-6">
                
                {/* Insights Summary */}
                <div className="bg-gradient-to-br from-[#11120D] to-[#2A2B24] rounded-xl p-4 text-white shadow-sm flex items-start gap-3">
                  <TrendingUp className="text-blue-400 mt-0.5 flex-shrink-0" size={20} />
                  <div>
                    <h3 className="font-semibold text-sm mb-1">Entity Summary</h3>
                    <p className="text-[#E8E6E1] text-xs leading-relaxed">
                      "{profile.entity.name}" is a {profile.entity.label.toLowerCase()} frequently discussed within Memora. 
                      It has been mentioned {profile.stats.mentions} times across your memory vault and is connected to {profile.stats.relationships} other distinct concepts.
                    </p>
                  </div>
                </div>

                {/* Related Entities Map */}
                <div className="space-y-2">
                  <h3 className="font-serif text-sm font-semibold text-[#11120D] flex items-center gap-2">
                    <Network size={16} className="text-[#A0988A]"/> Connected Concepts ({profile.related_entities.length})
                  </h3>
                  <div className="bg-white border border-[#e7e5e4] rounded-xl p-3 flex flex-col gap-1.5 max-h-[200px] overflow-y-auto">
                    {profile.related_entities.length > 0 ? profile.related_entities.map((rel, i) => (
                      <div 
                        key={i} 
                        onClick={() => onOpenEntity(rel.text)}
                        className="flex items-center justify-between p-2 rounded-lg hover:bg-[#FAFAF9] cursor-pointer transition-colors group"
                      >
                        <div className="flex flex-col min-w-0">
                          <span className="font-medium text-xs text-[#11120D] group-hover:text-blue-600 transition-colors truncate">{rel.text}</span>
                          <span className="text-[10px] text-[#A0988A] capitalize">{rel.label}</span>
                        </div>
                        <div className="flex items-center gap-2 flex-shrink-0">
                          <span className="text-[9px] px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 border border-amber-100 font-mono">
                            Strength: {rel.strength}
                          </span>
                          <LinkIcon size={12} className="text-[#A0988A] group-hover:text-blue-600" />
                        </div>
                      </div>
                    )) : (
                      <p className="text-[#A0988A] text-xs italic p-2">No connected concepts found.</p>
                    )}
                  </div>
                </div>

                {/* Timeline & Memories */}
                <div className="space-y-2">
                  <h3 className="font-serif text-sm font-semibold text-[#11120D] flex items-center gap-2">
                    <Clock size={16} className="text-[#A0988A]"/> Memory References ({profile.memory_references.length})
                  </h3>
                  <div className="space-y-2">
                    {profile.memory_references.slice(0, 8).map((mem) => (
                      <div 
                        key={mem.id} 
                        onClick={() => onOpenMemory(mem.id)}
                        className="bg-white border border-[#e7e5e4] rounded-xl p-3.5 hover:border-[#11120D] hover:shadow-sm cursor-pointer transition-all flex items-center justify-between group"
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <div className={`w-2 h-2 rounded-full flex-shrink-0 ${mem.type === 'episodic' ? 'bg-blue-500' : 'bg-green-500'}`}></div>
                          <span className="font-mono text-xs text-[#78716c] group-hover:text-[#11120D] transition-colors truncate">
                            {new Date(mem.created_at).toLocaleDateString()}
                          </span>
                        </div>
                        <div className="flex items-center gap-2 flex-shrink-0">
                          <span className="text-[10px] font-semibold px-1.5 py-0.5 bg-[#F0EFEA] text-[#565449] rounded uppercase tracking-wider">{mem.type}</span>
                          <div className="w-6 h-6 rounded-full bg-[#FAFAF9] text-[#11120D] flex items-center justify-center font-bold text-[10px] group-hover:bg-[#11120D] group-hover:text-white transition-colors">
                            {Math.round(mem.importance * 10)}
                          </div>
                        </div>
                      </div>
                    ))}
                    {profile.memory_references.length === 0 && (
                      <div className="p-6 border border-dashed border-[#e7e5e4] rounded-xl text-center text-[#A0988A] text-xs">
                        No memory references found.
                      </div>
                    )}
                  </div>
                </div>
              </div>
            ) : (
              <div className="h-full flex flex-col items-center justify-center text-[#A0988A] py-12">
                <AlertCircle size={36} className="mb-3 opacity-20" />
                <p className="text-xs">Entity profile could not be loaded.</p>
              </div>
            )}
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
