from fastapi import FastAPI, HTTPException, status, Request
from pydantic import BaseModel
from dotenv import load_dotenv
import weaviate
from weaviate.classes.init import Auth
from weaviate.classes.config import Configure
import os
import uuid
from contextlib import asynccontextmanager

load_dotenv()

weaviate_url = os.environ["REST_ENDPOINT_URL"]
weaviate_api_key = os.environ["ADMIN_API_KEY"]

client = None

class Note(BaseModel):
    title: str
    content: str

@asynccontextmanager
async def lifespan(fastapi_app: FastAPI):
    global client
    client = weaviate.connect_to_weaviate_cloud(
        cluster_url=weaviate_url,
        auth_credentials=Auth.api_key(weaviate_api_key),
    )
    if "Notes" not in client.collections.list_all():
        client.collections.create(
            name="Notes",
            vector_config=Configure.Vectors.text2vec_weaviate()
        )
    fastapi_app.state.weaviate_client = client
    fastapi_app.state.notes = client.collections.get("Notes")

    yield

    client.close()

app = FastAPI(lifespan=lifespan)

@app.post("/notes", status_code=status.HTTP_201_CREATED)
def create_note(note: Note, request: Request):
    notes = request.app.state.notes
    new_id = str(uuid.uuid4())
    notes.data.insert(
        properties={
            "title" : note.title,
            "content" : note.content
        },
        uuid=new_id
    )
    return {"message" : "Note created successfully", "ID" : new_id}

@app.get("/notes/{note_id}", status_code=status.HTTP_200_OK)
def get_note_by_id(note_id: str, request: Request):
    notes = request.app.state.notes
    note = notes.query.fetch_object_by_id(uuid=note_id)
    if note is None:
        raise HTTPException(status_code=404, detail=f"Note with id {note_id} doesnt exist: cannot get note")
    else:
        return note.properties

@app.patch("/notes/{note_id}", status_code=status.HTTP_200_OK)
def update_note(note_id: str, note: Note, request: Request):
    notes = request.app.state.notes
    if not notes.data.exists(note_id):
        raise HTTPException(status_code=404, detail=f"Note with id {note_id} doesnt exist: cannot update note")
    else:
        notes.data.update(
            uuid=note_id,
            properties={
                "title": note.title,
                "content": note.content
            }
        )
        return {"message" : "Note updated successfully"}

@app.delete("/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(note_id: str, request: Request):
    notes = request.app.state.notes
    if not notes.data.exists(note_id):
        raise HTTPException(status_code=404, detail=f"Note with id {note_id} doesnt exist: cannot delete")
    else:
        notes.data.delete_by_id(note_id)

@app.get("/search")
def sem_search(q: str, request: Request):
    notes = request.app.state.notes
    res = notes.query.near_text(
        query=q,
        limit=3
    )
    return [obj.properties for obj in res.objects]