"""The submission archive MeF expects (MeF Submission Composition Guide):

    <SubmissionId>.zip
        manifest/manifest.xml     fixed name and place
        xml/submission.xml        the only file in xml/
        attachment/...            PDFs, when there are any (not produced yet)

The zip must hold no directory entries of its own.
"""
import datetime
import io
import zipfile


def submission_id(efin: str, sent_on: datetime.date, sequence: int) -> str:
    """20 characters: EFIN (6), the year the return is sent (4), the day of that year (3) and a
    7-digit number that is unique for the EFIN on that day."""
    efin = str(efin)
    if len(efin) != 6 or not efin.isdigit():
        raise ValueError("an EFIN is six digits")
    if not 0 <= sequence <= 9_999_999:
        raise ValueError("the sequence number must fit in seven digits")
    return f"{efin}{sent_on.year:04d}{sent_on.timetuple().tm_yday:03d}{sequence:07d}"


def archive(manifest_xml: bytes, return_xml: bytes) -> bytes:
    """The zip's bytes. Name the file `<SubmissionId>.zip`."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest/manifest.xml", manifest_xml)
        z.writestr("xml/submission.xml", return_xml)
    return out.getvalue()
