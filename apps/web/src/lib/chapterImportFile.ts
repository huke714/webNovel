export const CHAPTER_IMPORT_ACCEPT =
  ".txt,.md,.markdown,.docx,text/plain,text/markdown,application/vnd.openxmlformats-officedocument.wordprocessingml.document";

const IMPORT_EXTENSIONS = [".txt", ".md", ".markdown", ".docx"];

export function isImportableChapterFile(file: File): boolean {
  const name = file.name.toLowerCase();
  if (IMPORT_EXTENSIONS.some((ext) => name.endsWith(ext))) return true;
  const type = (file.type || "").toLowerCase();
  return (
    type === "text/plain" ||
    type === "text/markdown" ||
    type === "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
  );
}

export function pickImportableFile(files: FileList | File[] | null | undefined): File | null {
  if (!files) return null;
  for (const file of Array.from(files)) {
    if (isImportableChapterFile(file)) return file;
  }
  return null;
}

export function hasFileDrag(dataTransfer: DataTransfer | null): boolean {
  return Array.from(dataTransfer?.types ?? []).includes("Files");
}
