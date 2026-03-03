from pydantic import BaseModel, ConfigDict
from abc import ABC, abstractmethod
from typing import List
from llama_index.core.schema import TextNode, ImageNode

class BaseStore(BaseModel, ABC):
    model_config = ConfigDict(arbitrary_types_allowed=True)
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    @abstractmethod
    def add_text_nodes(self, nodes: List[TextNode]):
        pass

    @abstractmethod
    def add_image_nodes(self, nodes: List[ImageNode]):
        pass

    @abstractmethod
    def get_multi_modal_index(self):
       pass