from llm.base import BaseLLM
from typing import Optional
from pydantic import PrivateAttr
from openai import OpenAI


class OpenAILikeLLM(BaseLLM):
    _client: OpenAI = PrivateAttr()

    def __init__(self, model: str, api_key: str, api_base: str, **kwargs):
        super().__init__(model=model, api_key=api_key, api_base=api_base, **kwargs)
        self._client = OpenAI(
            api_key=api_key,
            base_url=api_base,
        )


    def generate_text(self, prompt: str, image_path: Optional[str] = None, stream: bool = False, enable_thinking: bool = False) -> str:
        reasoning_content = ""  # 定义完整思考过程
        answer_content = ""     # 定义完整回复
        is_answering = False   # 判断是否结束思考过程并开始回复
        # 创建聊天完成请求
        completion = self._client.chat.completions.create(
           model=self.model,
           # 根据输入参数image_path选择性注入image_url到messages
           messages=[
               {
                   "role": "user",
                   "content": (
                       [
                           {
                               "type": "image_url",
                               "image_url": {
                                   "url": image_path
                               }
                           }
                       ] if image_path else []
                   ) + [
                       {"type": "text", "text": prompt or "这道题怎么解答？"}
                   ]
               }
           ],
            stream=stream,
            # enable_thinking 参数开启思考过程，thinking_budget 参数设置最大推理过程 Token 数
            extra_body={
                "enable_thinking": enable_thinking,
                "thinking_budget": 81920
            }
        )

        if stream or enable_thinking:
            if enable_thinking:
                print("\n" + "=" * 20 + "思考过程" + "=" * 20 + "\n")
            for chunk in completion:
                delta = chunk.choices[0].delta
                if hasattr(delta, 'reasoning_content') and delta.reasoning_content != None:
                    print(delta.reasoning_content, end='', flush=True)
                    reasoning_content += delta.reasoning_content
                    continue
                if delta.content != "" and is_answering is False:
                    print("\n" + "=" * 20 + "完整回复" + "=" * 20 + "\n")
                    is_answering = True
                    print(delta.content, end='', flush=True)
                    answer_content += delta.content

            return answer_content
        result = completion.choices[0].message.content if completion and hasattr(completion, 'choices') else ""
        return result
        

    def generate_image(self, prompt: str, image_path: Optional[str] = None) -> str:
        return ""