import { redirect } from "next/navigation";

/** Legacy route — merged into world + characters pages. */
export default function LibraryRedirectPage({ params }: { params: { id: string } }) {
  redirect(`/books/${params.id}/bible?tab=world`);
}
