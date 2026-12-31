import type en from "../en";
import app from "./app";
import files from "./files";
import home from "./home";
import pages from "./pages";
import statements from "./statements";
import transactions from "./transactions";
import wealth from "./wealth";
import words from "./words";

const zh: typeof en = { app, home, statements, transactions, files, wealth, words, pages };

export default zh;
