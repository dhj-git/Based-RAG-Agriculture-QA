from chromadb.utils import embedding_functions
import chromadb

embedding_fn = embedding_functions.OpenAIEmbeddingFunction(
    api_key="ollama",
    api_base="http://localhost:11434/v1",
    model_name="nomic-embed-text:latest"
)

client = chromadb.Client()

col = client.create_collection(
    name="ollama_test",
    embedding_function=embedding_fn
)

col.add(
    documents=["昇腾NPU部署Qwen embedding模型", "Ollama本地向量检索"],
    ids=["1", "2"]
)

res = col.query(
    query_texts=["如何本地部署embedding模型"],
    n_results=2
)

print(res)
