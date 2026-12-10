import { internalMutation as mutation, internalQuery as query } from "./_generated/server";
import { v } from "convex/values";

// CODEX-FIX: expose document metadata and Convex File Storage operations for backend ingestion.
export const generateUploadUrl = mutation({
  args: {},
  handler: async (ctx) => {
    return await ctx.storage.generateUploadUrl();
  },
});

export const createDocument = mutation({
  args: {
    docId: v.string(),
    name: v.string(),
    sourceType: v.union(
      v.literal("pdf"),
      v.literal("docx"),
      v.literal("txt"),
      v.literal("webpage"),
    ),
    sourceUrl: v.optional(v.string()),
    storageId: v.optional(v.id("_storage")),
    jobId: v.optional(v.string()),
    fileSizeBytes: v.optional(v.number()),
    indicOcr: v.optional(v.boolean()),
    sha256: v.optional(v.string()),
  },
  handler: async (ctx, args) => {
    const now = Date.now();
    const { jobId, ...document } = args;
    if (document.sha256 && jobId) {
      const existing = await ctx.db.query("documents").withIndex("by_sha256", q => q.eq("sha256", document.sha256)).first();
      if (existing) {
        if (document.storageId) await ctx.storage.delete(document.storageId);
        return null;
      }
    }
    if (jobId) {
      await ctx.db.insert("ingestionJobs", { jobId, docId: document.docId, sourceType: document.sourceType,
        sourceUrl: document.sourceUrl, status: "pending", createdAt: now, updatedAt: now });
    }
    return await ctx.db.insert("documents", {
      ...document,
      ingestionStatus: "pending",
      createdAt: now,
      updatedAt: now,
    });
  },
});

export const updateDocument = mutation({
  args: {
    docId: v.string(),
    ingestionStatus: v.optional(
      v.union(
        v.literal("pending"),
        v.literal("processing"),
        v.literal("done"),
        v.literal("failed"),
      ),
    ),
    storageId: v.optional(v.id("_storage")),
    chunkCount: v.optional(v.number()),
    imageCount: v.optional(v.number()),
    errorMessage: v.optional(v.string()),
    progressMessage: v.optional(v.string()),
  },
  handler: async (ctx, args) => {
    const { docId, progressMessage, ...updates } = args;
    void progressMessage;
    const doc = await ctx.db
      .query("documents")
      .withIndex("by_doc_id", (q) => q.eq("docId", docId))
      .unique();
    if (!doc) throw new Error(`Document ${docId} not found`);
    await ctx.db.patch(doc._id, { ...updates, updatedAt: Date.now() });
    return doc._id;
  },
});

export const beginDeletion = mutation({
  args: { docId: v.string() },
  handler: async (ctx, { docId }) => {
    const doc = await ctx.db.query("documents").withIndex("by_doc_id", q => q.eq("docId", docId)).unique();
    if (!doc) return true;
    const jobs = await ctx.db.query("ingestionJobs").withIndex("by_document", q => q.eq("docId", docId)).collect();
    if (jobs.some(j => j.status === "pending" || j.status === "processing")) return false;
    await ctx.db.patch(doc._id, { deleting: true });
    return true;
  },
});

export const finishIndex = mutation({
  args: { docId: v.string(), jobId: v.string(), chunks: v.number(), images: v.number() },
  handler: async (ctx, args) => {
    const doc = await ctx.db.query("documents").withIndex("by_doc_id", q => q.eq("docId", args.docId)).unique();
    const job = await ctx.db.query("ingestionJobs").withIndex("by_job_id", q => q.eq("jobId", args.jobId)).unique();
    if (!doc || doc.deleting || !job || job.docId !== args.docId) throw new Error("Invalid index completion");
    if (job.status === "done") return;
    const updatedAt = Date.now();
    await ctx.db.patch(doc._id, { ingestionStatus: "done", chunkCount: args.chunks,
      imageCount: args.images, errorMessage: undefined, updatedAt });
    await ctx.db.patch(job._id, { status: "done", totalChunks: args.chunks, processedChunks: args.chunks,
      progressMessage: "Done", errorMessage: undefined, updatedAt });
  },
});

export const deleteDocument = mutation({
  args: { docId: v.string() },
  handler: async (ctx, args) => {
    const doc = await ctx.db
      .query("documents")
      .withIndex("by_doc_id", (q) => q.eq("docId", args.docId))
      .unique();
    if (!doc) return null;
    if (doc.storageId) {
      await ctx.storage.delete(doc.storageId);
    }
    await ctx.db.delete(doc._id);
    return doc._id;
  },
});

export const getDocumentByHash = query({
  args: { sha256: v.string() },
  handler: async (ctx, args) => {
    return await ctx.db
      .query("documents")
      .withIndex("by_sha256", (q) => q.eq("sha256", args.sha256))
      .unique();
  },
});

export const pageDocuments = query({
  args: { cursor: v.optional(v.string()), limit: v.number() },
  handler: async (ctx, args) => {
    const result = await ctx.db.query("documents").order("desc")
      .paginate({ cursor: args.cursor ?? null, numItems: Math.min(100, Math.max(1, args.limit)) });
    return { documents: result.page, nextCursor: result.isDone ? null : result.continueCursor };
  },
});

export const listDocuments = query({
  args: {},
  handler: async (ctx) => {
    return await ctx.db.query("documents").order("desc").collect();
  },
});

export const getDocumentDownloadUrl = query({
  args: { docId: v.string() },
  handler: async (ctx, args) => {
    const doc = await ctx.db
      .query("documents")
      .withIndex("by_doc_id", (q) => q.eq("docId", args.docId))
      .unique();
    if (!doc || !doc.storageId) return null;
    return await ctx.storage.getUrl(doc.storageId);
  },
});

export const pendingDeletions = query({
  args: {},
  handler: async ctx => (await ctx.db.query("documents")
    .withIndex("by_deletion", q => q.eq("deleting", true)).collect()).map(doc => doc.docId),
});
