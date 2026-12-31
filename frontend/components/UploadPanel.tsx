"use client";

import { useRef, useState } from "react";

// Must match MAX_UPLOAD_MB on the API, which is the enforced limit.
const MAX_UPLOAD_MB = 10;

interface UploadPanelProps {
  label: string;
  description: string;
  accept?: string;
  file: File | null;
  onFileChange: (file: File | null) => void;
}

export function UploadPanel({
  label,
  description,
  accept = ".pdf,application/pdf",
  file,
  onFileChange,
}: UploadPanelProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);

  function handleFiles(selected: FileList | null) {
    const nextFile = selected?.[0] ?? null;
    let problem: string | null = null;
    if (nextFile && nextFile.type !== "application/pdf") {
      problem = "Please choose a PDF file.";
    } else if (nextFile && nextFile.size > MAX_UPLOAD_MB * 1024 * 1024) {
      problem = `That file is larger than ${MAX_UPLOAD_MB} MB. Please choose a smaller PDF.`;
    }
    setFileError(problem);
    // Reset so that choosing the same file again still triggers onChange.
    if (inputRef.current) {
      inputRef.current.value = "";
    }
    onFileChange(problem ? null : nextFile);
  }

  return (
    <div className="flex h-full flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-4">
        <h2 className="text-lg font-semibold text-slate-900">{label}</h2>
        <p className="mt-1 text-sm text-slate-600">{description}</p>
      </div>

      <div
        className={`flex flex-1 cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition ${
          isDragging
            ? "border-brand-600 bg-brand-50"
            : "border-slate-300 bg-slate-50 hover:border-brand-600 hover:bg-brand-50"
        }`}
        onClick={() => inputRef.current?.click()}
        onDragOver={(event) => {
          event.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setIsDragging(false);
          handleFiles(event.dataTransfer.files);
        }}
      >
        <div className="rounded-full bg-white px-3 py-1 text-xs font-medium uppercase tracking-wide text-brand-700 shadow-sm">
          PDF Upload
        </div>
        <p className="mt-4 text-base font-medium text-slate-900">
          {file ? file.name : "Drag and drop your PDF here"}
        </p>
        <p className="mt-2 text-sm text-slate-500">or click to browse</p>
        <p className="mt-1 text-xs text-slate-500">PDF only, up to {MAX_UPLOAD_MB} MB and 40 pages</p>
        {file ? (
          <button
            type="button"
            className="mt-4 text-sm font-medium text-red-600 hover:text-red-700"
            onClick={(event) => {
              event.stopPropagation();
              setFileError(null);
              onFileChange(null);
              if (inputRef.current) {
                inputRef.current.value = "";
              }
            }}
          >
            Remove file
          </button>
        ) : null}
      </div>

      {fileError ? (
        <p role="alert" className="mt-3 text-sm text-red-700">
          {fileError}
        </p>
      ) : null}

      <input
        ref={inputRef}
        type="file"
        accept={accept}
        className="hidden"
        onChange={(event) => handleFiles(event.target.files)}
      />
    </div>
  );
}
