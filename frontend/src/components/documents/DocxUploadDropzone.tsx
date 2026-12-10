import { useRef, useState } from "react";
import { Upload } from "lucide-react";

interface DocxUploadDropzoneProps {
  uploading: boolean;
  onUpload: (file: File) => void;
}

export function DocxUploadDropzone({ uploading, onUpload }: DocxUploadDropzoneProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  const handleFile = (file: File | undefined) => {
    setValidationError(null);
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".docx")) {
      setValidationError("Only .docx manuscripts are supported.");
      return;
    }
    if (file.size === 0) {
      setValidationError("The selected file is empty.");
      return;
    }
    onUpload(file);
  };

  return (
    <div className="space-y-2">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          handleFile(e.dataTransfer.files?.[0]);
        }}
        className={`rounded-md border border-dashed p-6 text-center transition-colors ${
          dragging
            ? "border-[#293B50] bg-[#DCE5F2]/50"
            : "border-[#C8BFB2] bg-[#FCFBF8]"
        }`}
      >
        <Upload className="mx-auto h-6 w-6 text-[#526275]" aria-hidden="true" />
        <p className="mt-2 font-serif text-base font-medium text-[#293B50]">
          Upload Research Manuscript (.docx)
        </p>
        <p className="mt-1 text-xs text-[#526275]">
          Files are validated for ZIP/DOCX structure and stored securely outside the web root.
        </p>

        <input
          ref={inputRef}
          type="file"
          accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          aria-label="Select DOCX manuscript file"
          className="sr-only"
          disabled={uploading}
          onChange={(e) => {
            handleFile(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        <button
          type="button"
          disabled={uploading}
          onClick={() => inputRef.current?.click()}
          className="mt-4 rounded bg-[#293B50] px-4 py-2 text-sm font-medium text-white hover:bg-[#1E2C3C] disabled:opacity-50"
        >
          {uploading ? "Uploading & Extracting..." : "Select DOCX File"}
        </button>
      </div>

      {validationError ? (
        <p role="alert" className="text-xs font-medium text-[#991B1B]">
          {validationError}
        </p>
      ) : null}
    </div>
  );
}
