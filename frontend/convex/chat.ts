import { paginationOptsValidator } from "convex/server";
import { ConvexError, v } from "convex/values";
import { internalMutation as mutation, internalQuery as query } from "./_generated/server";

// CODEX-FIX: persist chat sessions/messages in Convex so history survives backend restarts.
export const createSession = mutation({
  args: { userId: v.string(), title: v.optional(v.string()) },
  handler: async (ctx, args) => {
    const now = Date.now();
    return await ctx.db.insert("chatSessions", {
      userId: args.userId,
      title: args.title ?? "New Chat",
      createdAt: now,
      updatedAt: now,
      messageCount: 0,
    });
  },
});

export const listSessions = query({
  args: { userId: v.string() },
  handler: async (ctx, args) => {
    return await ctx.db
      .query("chatSessions")
      .withIndex("by_user_updated", (q) => q.eq("userId", args.userId))
      .order("desc")
      .take(50);
  },
});

export const saveExchange = mutation({
  args: {
    userId: v.string(),
    sessionId: v.id("chatSessions"),
    question: v.string(),
    answer: v.string(),
    citations: v.optional(
      v.array(
        v.object({
          docId: v.string(),
          docName: v.string(),
          pageNumber: v.optional(v.number()),
          chunkIndex: v.optional(v.number()),
          relevanceScore: v.optional(v.number()),
          sourceUrl: v.optional(v.string()),
          chunkPreview: v.optional(v.string()),
          isImageChunk: v.optional(v.boolean()),
        }),
      ),
    ),
    llmProvider: v.string(),
    durationMs: v.number(),
  },
  handler: async (ctx, args) => {
    const session = await ctx.db.get(args.sessionId);
    if (!session || session.userId !== args.userId) throw new ConvexError("SESSION_UNAVAILABLE");
    const now = Date.now();
    const sessionId = session._id;
    await ctx.db.insert("chatMessages", { sessionId, role: "user", content: args.question, createdAt: now });
    await ctx.db.insert("chatMessages", { sessionId, role: "assistant", content: args.answer, createdAt: now,
      citations: args.citations, llmProvider: args.llmProvider, durationMs: args.durationMs });
    await ctx.db.patch(sessionId, { updatedAt: now, messageCount: session.messageCount + 2,
      title: session.messageCount === 0 ? args.question.slice(0, 60) : session.title });
  },
});

export const getMessages = query({
  args: {
    userId: v.string(), sessionId: v.id("chatSessions"),
    paginationOpts: paginationOptsValidator,
  },
  handler: async (ctx, args) => {
    const session = await ctx.db.get(args.sessionId);
    if (!session || session.userId !== args.userId) throw new ConvexError("SESSION_UNAVAILABLE");
    return await ctx.db
      .query("chatMessages")
      .withIndex("by_session_created", (q) => q.eq("sessionId", args.sessionId))
      .order("asc")
      .paginate(args.paginationOpts);
  },
});

export const getLastNMessages = query({
  args: { userId: v.string(), sessionId: v.id("chatSessions"), n: v.number() },
  handler: async (ctx, args) => {
    const session = await ctx.db.get(args.sessionId);
    if (!session || session.userId !== args.userId) throw new ConvexError("SESSION_UNAVAILABLE");
    return await ctx.db
      .query("chatMessages")
      .withIndex("by_session_created", (q) => q.eq("sessionId", args.sessionId))
      .order("desc")
      .take(args.n);
  },
});

export const deleteSession = mutation({
  args: { userId: v.string(), sessionId: v.id("chatSessions") },
  handler: async (ctx, args) => {
    const session = await ctx.db.get(args.sessionId);
    if (!session || session.userId !== args.userId) throw new ConvexError("SESSION_UNAVAILABLE");
    const messages = await ctx.db
      .query("chatMessages")
      .withIndex("by_session", (q) => q.eq("sessionId", args.sessionId))
      .collect();
    for (const msg of messages) {
      await ctx.db.delete(msg._id);
    }
    await ctx.db.delete(args.sessionId);
  },
});
