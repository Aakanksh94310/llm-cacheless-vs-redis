from __future__ import annotations


def build_prompt(
    context: str,
    conversation: list[dict],
    user_question: str,
) -> str:
    # Aggressive "Instruct" format for local LLMs
    prompt = "INSTRUCTIONS: You are a direct knowledge assistant. Answer the question using the context below. If context is missing, use your own knowledge. Do not greet or intro. Just the facts.\n\n"
    
    if context.strip():
        prompt += f"CONTEXT:\n{context}\n\n"
    
    if conversation:
        prompt += "HISTORY:\n"
        for m in conversation[-2:]:
            prompt += f"{m['role']}: {m['content']}\n"
        prompt += "\n"
    
    prompt += f"QUESTION: {user_question}\n"
    prompt += "ANSWER:"
    
    return prompt
