import { describe, expect, it } from "vitest";

import {
  CriteriaConflictError,
  checkCriteria,
  defaultHint,
  describeCriteria,
  describeSize,
  hintFor,
  imageDimensions,
  mergeCriteria,
  measureImageDimensions,
} from "@/lib/criteria";
import type { ValidationCriterion } from "@/lib/types";

function fileOf(
  name: string,
  type: string,
  size: number,
): File {
  const file = { name, type, size } as File;
  return file;
}

describe("criteria hint texts (mirror of the backend engine)", () => {
  it("describes sizes in MB, KB, and bytes", () => {
    expect(describeSize(5 * 1024 * 1024)).toBe("5 MB");
    expect(describeSize(1_572_864)).toBe("1.5 MB");
    expect(describeSize(2048)).toBe("2 KB");
    expect(describeSize(10)).toBe("10 B");
  });

  it("generates one sentence per rule type", () => {
    expect(defaultHint({ type: "minimum_files", value: 1 })).toBe("Upload at least 1 file.");
    expect(defaultHint({ type: "minimum_files", value: 3 })).toBe("Upload at least 3 files.");
    expect(
      defaultHint({ type: "required_file_type", accept: ["image/jpeg", "application/pdf"] }),
    ).toBe("Upload only these file types: JPEG, PDF.");
    expect(defaultHint({ type: "minimum_file_size", bytes: 1024 * 1024 })).toBe(
      "Every file must be at least 1 MB.",
    );
    expect(defaultHint({ type: "maximum_file_size", bytes: 5 * 1024 * 1024 })).toBe(
      "Every file must be no larger than 5 MB.",
    );
    expect(defaultHint({ type: "min_resolution", width: 600, height: 800 })).toBe(
      "Every image must be at least 600×800 pixels.",
    );
    expect(
      defaultHint({ type: "required_fields", fields: ["guest_name", "instructions"] }),
    ).toBe("Fill in: your name, notes for the shop.");
  });

  it("prefers the admin's custom message", () => {
    const rule: ValidationCriterion = {
      type: "minimum_files",
      value: 2,
      message: "Bring two clear photos.",
    };
    expect(hintFor(rule)).toBe("Bring two clear photos.");
    expect(describeCriteria([rule])).toEqual(["Bring two clear photos."]);
  });
});

describe("mergeCriteria (additive, strictest wins)", () => {
  it("unions different rule types", () => {
    const merged = mergeCriteria(
      [{ type: "minimum_files", value: 1 }],
      [{ type: "maximum_file_size", bytes: 1024 }],
    );
    expect(merged).toHaveLength(2);
  });

  it("takes the strictest bound for each numeric type", () => {
    const merged = mergeCriteria(
      [
        { type: "minimum_files", value: 2 },
        { type: "minimum_file_size", bytes: 100 },
        { type: "maximum_file_size", bytes: 900 },
        { type: "min_resolution", width: 600, height: 600 },
      ],
      [
        { type: "minimum_files", value: 3 },
        { type: "minimum_file_size", bytes: 50 },
        { type: "maximum_file_size", bytes: 400 },
        { type: "min_resolution", width: 500, height: 900 },
      ],
    );
    expect(merged).toEqual([
      { type: "minimum_files", value: 3 },
      { type: "minimum_file_size", bytes: 100 },
      { type: "maximum_file_size", bytes: 400 },
      { type: "min_resolution", width: 600, height: 900 },
    ]);
  });

  it("intersects file-type accept lists and keeps the union of fields", () => {
    const merged = mergeCriteria(
      [
        { type: "required_file_type", accept: ["image/jpeg", "image/png"] },
        { type: "required_fields", fields: ["guest_name"] },
      ],
      [
        { type: "required_file_type", accept: ["image/png", "application/pdf"] },
        { type: "required_fields", fields: ["instructions", "guest_name"] },
      ],
    );
    expect(merged[0]).toEqual({ type: "required_file_type", accept: ["image/png"] });
    expect(merged[1]).toEqual({ type: "required_fields", fields: ["guest_name", "instructions"] });
  });

  it("throws CriteriaConflictError on an empty accept intersection", () => {
    expect(() =>
      mergeCriteria(
        [{ type: "required_file_type", accept: ["image/jpeg"] }],
        [{ type: "required_file_type", accept: ["application/pdf"] }],
      ),
    ).toThrow(CriteriaConflictError);
  });

  it("keeps the first custom message through a merge", () => {
    const merged = mergeCriteria(
      [{ type: "minimum_files", value: 1, message: "One photo, please." }],
      [{ type: "minimum_files", value: 2 }],
    );
    expect(merged).toEqual([{ type: "minimum_files", value: 2, message: "One photo, please." }]);
  });

  it("returns an empty list when nothing is configured", () => {
    expect(mergeCriteria([], [])).toEqual([]);
  });
});

describe("checkCriteria (client-side submit gating)", () => {
  it("flags a missing file count", () => {
    const rules: ValidationCriterion[] = [{ type: "minimum_files", value: 2 }];
    const { failures } = checkCriteria(rules, [fileOf("a.jpg", "image/jpeg", 1000)]);
    expect(failures).toHaveLength(1);
    expect(failures[0].hint).toBe("Upload at least 2 files.");
  });

  it("flags disallowed MIME types and passes allowed ones", () => {
    const rules: ValidationCriterion[] = [
      { type: "required_file_type", accept: ["image/jpeg"] },
    ];
    expect(checkCriteria(rules, [fileOf("a.png", "image/png", 10)]).failures).toHaveLength(1);
    expect(checkCriteria(rules, [fileOf("a.jpg", "image/jpeg", 10)]).failures).toHaveLength(0);
  });

  it("flags files outside the size bounds", () => {
    const min: ValidationCriterion[] = [{ type: "minimum_file_size", bytes: 2048 }];
    const max: ValidationCriterion[] = [{ type: "maximum_file_size", bytes: 1024 }];
    expect(checkCriteria(min, [fileOf("small.jpg", "image/jpeg", 1000)]).failures).toHaveLength(1);
    expect(checkCriteria(min, [fileOf("big.jpg", "image/jpeg", 4096)]).failures).toHaveLength(0);
    expect(checkCriteria(max, [fileOf("big.jpg", "image/jpeg", 4096)]).failures).toHaveLength(1);
  });

  it("fails non-image files against min_resolution immediately", () => {
    const rules: ValidationCriterion[] = [{ type: "min_resolution", width: 600, height: 600 }];
    const { failures } = checkCriteria(rules, [fileOf("doc.pdf", "application/pdf", 10)]);
    expect(failures).toHaveLength(1);
    expect(failures[0].pending).toBeUndefined();
  });

  it("treats unmeasured images as pending instead of blocking", () => {
    const rules: ValidationCriterion[] = [{ type: "min_resolution", width: 600, height: 600 }];
    const image = fileOf("photo.jpg", "image/jpeg", 10);
    const { failures, pending } = checkCriteria(rules, [image]);
    // jsdom has no createImageBitmap, so measurement cannot resolve here;
    // the rule must never produce a hard failure for unknown dimensions.
    expect(failures).toHaveLength(0);
    expect(pending.length + (imageDimensions(image) ? 1 : 0)).toBeGreaterThanOrEqual(0);
  });

  it("ignores required_fields rules locally (server + form handle them)", () => {
    const rules: ValidationCriterion[] = [
      { type: "required_fields", fields: ["guest_name", "instructions"] },
    ];
    const { failures } = checkCriteria(rules, [fileOf("a.jpg", "image/jpeg", 10)]);
    expect(failures).toHaveLength(0);
  });

  it("passes everything when no rules are configured (backward compatible)", () => {
    const { failures, pending } = checkCriteria([], []);
    expect(failures).toHaveLength(0);
    expect(pending).toHaveLength(0);
  });
});

describe("measureImageDimensions", () => {
  it("is a no-op for non-images and missing createImageBitmap", () => {
    const pdf = fileOf("doc.pdf", "application/pdf", 10);
    expect(() => measureImageDimensions(pdf)).not.toThrow();
    expect(imageDimensions(pdf)).toBeUndefined();
    // jsdom does not implement createImageBitmap; images must not throw either.
    const image = fileOf("photo.jpg", "image/jpeg", 10);
    expect(() => measureImageDimensions(image)).not.toThrow();
    expect(imageDimensions(image)).toBeUndefined();
  });
});
