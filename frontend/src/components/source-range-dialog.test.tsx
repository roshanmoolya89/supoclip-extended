import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";

import { SourceRangeDialog } from "./source-range-dialog";
import messages from "../../messages/en/home.json";

it("offers an eight-hour split, submits the selected part size, and reuses the key on retry", async () => {
  const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(Response.json({ detail: "Please retry" }, { status: 503 })));
  vi.stubGlobal("fetch", fetchMock);
  try {
    render(
      <NextIntlClientProvider locale="en" timeZone="UTC" messages={{ home: messages }}>
        <SourceRangeDialog
          choices={{ source_duration_seconds: 28800, part_limit_seconds: 5400, part_size_options_seconds: [3600, 5400], range_download_capability: "efficient" }}
          payload={{ source: { url: "https://www.twitch.tv/videos/100654321" } }}
          onClose={vi.fn()}
        />
      </NextIntlClientProvider>,
    );
    const submit = screen.getByRole("button", { name: "Start processing" });
    fireEvent.change(screen.getByRole("textbox", { name: "End time (HH:MM:SS)" }), { target: { value: "03:00:00" } });
    expect(submit).toBeDisabled();
    fireEvent.click(screen.getByRole("radio", { name: "Process the full video in parts" }));
    expect(screen.getByText("6 parts")).toBeInTheDocument();
    expect(screen.getByText("07:30:00 – 08:00:00")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: "60 minutes per part" }));
    expect(screen.getByText("8 parts")).toBeInTheDocument();

    fireEvent.click(submit);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Please retry"));
    fireEvent.click(submit);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    const first = fetchMock.mock.calls[0][1];
    const second = fetchMock.mock.calls[1][1];
    expect(JSON.parse(first.body).source_processing).toEqual({ mode: "split_full_source", part_size_seconds: 3600 });
    expect(second.headers["Idempotency-Key"]).toBe(first.headers["Idempotency-Key"]);
  } finally {
    vi.unstubAllGlobals();
  }
});
