
import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { RoleProvider, useViewerRole } from '../../context/RoleContext';
import { LoginPage } from '../../pages/LoginPage';
import { BusinessPage } from './BusinessPage';
import '../../index.css';

function Preview() {
 const {account} = useViewerRole();
 return account ? <BusinessPage /> : <LoginPage />;
}
ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode><BrowserRouter><RoleProvider><Preview /></RoleProvider></BrowserRouter></React.StrictMode>);
