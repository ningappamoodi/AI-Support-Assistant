import { useCallback, useEffect, useState } from 'react';
import { listDocuments, uploadDocument } from '../services/api';
import type { DocumentMetadata, DocumentUploadResponse } from '../types';

export function useDocuments() {
  const [documents, setDocuments] = useState<DocumentMetadata[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const response = await listDocuments();
      setDocuments(response.documents);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load documents.');
    } finally {
      setIsLoading(false);
    }
  }, []);

  const upload = useCallback(
    async (file: File): Promise<DocumentUploadResponse> => {
      setError(null);
      const uploaded = await uploadDocument(file);
      await refresh();
      return uploaded;
    },
    [refresh],
  );

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { documents, isLoading, error, refresh, upload };
}
