import ollama
from datetime import datetime


class PersonalAssistant:
    def __init__(self, model='llama3', storage_file='chat_history.json', name='Akepson'):
        self.model = model
        self.name = name  # we define the name here
        #Historics unique in memoric. Nothing is written on the driver.
        self.history = [
            { "role": "system", "content": f"Your name is {self.name}. You are a helpful personal assistant."}

        ]

    def chat(self):
        print(f"--- {self.name} is online (Model: {self.model}) ---")
        print("Type 'quit' or 'exit' to stop.\n")

        while True:
            user_input = input("You: ")

            if user_input.lower() in ['quit', 'exit']:
                print(f"{self.name}: Goodbye!")
                break

            self.history.append({"role": "user", "content": user_input})

            try:
                print(f"\n{self.name}: ", end="", flush=True)


                assistant_response = ""
                for chunk in ollama.chat(model=self.model, messages=self.history, stream=True):
                    token = chunk["message"]["content"]
                    print(token, end="", flush=True)
                    assistant_response += token



                print("\n")

                self.history.append({"role": "assistant", "content": assistant_response})

            except Exception as e:
                print(f"An error occurred: {e}")


if __name__ == "__main__":

    assistant = PersonalAssistant(name='Akepson')
    assistant.chat()
