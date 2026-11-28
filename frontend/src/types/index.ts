export type DocumentType = 'pdf' | 'txt';
export type ProcessingStatus = 'processed' | 'failed';

export interface DocumentMetadata {
  document_id: string;
  filename: string;
  file_type: DocumentType;
  upload_timestamp: string;
  total_pages: number | null;
  extracted_characters: number;
  processing_status: ProcessingStatus;
}

export interface DocumentUploadResponse extends DocumentMetadata {
  message: string;
}

export interface DocumentListResponse {
  documents: DocumentMetadata[];
}

export interface SourceReference {
  document_id: string;
  filename: string;
  chunk_index: number;
  score: number;
  snippet: string;
}

export interface ChatRequest {
  query: string;
  top_k?: number;
}

export interface ChatResponse {
  answer: string;
  sources: SourceReference[];
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  sources?: SourceReference[];
}

export interface HealthResponse {
  status: string;
}
