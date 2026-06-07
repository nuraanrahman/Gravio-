# Retrieval-Augmented Generation Fundamentals

Retrieval-Augmented Generation, or RAG, is an architecture that pairs a large
language model with an external knowledge store. Instead of relying solely on
what the model memorized during training, the system first retrieves relevant
passages from a document collection and then asks the model to compose an
answer grounded in those passages. This combination addresses two well-known
weaknesses of standalone language models: hallucination, where the model states
plausible-sounding facts that are not true, and staleness, where the model's
knowledge stops at its training cutoff and cannot reflect new or private
information.

A typical RAG pipeline has four stages. First, source documents are split into
smaller chunks, because feeding an entire document into the model would exceed
its context window and dilute the relevance of any single passage. Second, each
chunk is converted into a numerical vector embedding that captures its meaning.
Third, when a user asks a question, the system searches the chunk collection for
the passages whose embeddings are closest to the question's embedding, and may
combine that with keyword search for extra precision. Fourth, the retrieved
passages are inserted into a prompt alongside the user's question, and the
language model generates an answer that cites which passages it drew from.

Grounding is the property that an answer's claims can be traced back to the
retrieved passages. A well-grounded RAG system should refuse to answer, or
clearly say it does not know, when the retrieved passages do not contain enough
information to support a confident response — rather than inventing an answer
from the model's general knowledge. This refusal behavior is one of the
clearest signals that a RAG system is trustworthy, because it shows the system
is checking its own output against the evidence it was given instead of just
producing fluent text.

Citations are another important grounding mechanism. When a RAG system labels
each retrieved passage with a number — for example [1], [2], [3] — and the
generated answer references those numbers inline, a reader can verify every
claim by following the citation back to its source passage. This turns the
system's output from an opaque assertion into something a user can audit, which
matters enormously in domains like law, medicine, or internal company knowledge
bases where being wrong has real consequences.

RAG systems are commonly evaluated along three axes: faithfulness (does the
answer's content actually appear in, or follow from, the retrieved context, with
no invented facts), answer relevancy (does the answer actually address the
question that was asked, rather than wandering off topic), and context
precision (are the retrieved passages actually useful for answering the
question, or is the system pulling in irrelevant material that wastes space and
confuses the model). A production-quality RAG system should score highly on all
three, because a system that retrieves perfect passages but writes an unfaithful
answer is just as broken as one that writes a faithful answer to the wrong
passages.
